"""The AI GM: the other team's GM explains its answer to a trade, in plain English.

Who decides what:
  - The value model (app/valuation/) DECIDES: accept or decline, and what to ask
    for instead (counter.py). It's plain Python, so it's fast, free, testable, and gives the same answer every time.
  - Claude EXPLAINS that decision, like a real GM talking to the other GM. It
    gets the verdict's numbers up front, and a TOOL it can call to look up any
    player in the trade (age, contract, injury...) when it wants a reason.

A "tool" is a Python function Claude is allowed to ask us to run. Claude never
runs code itself: it replies "please call get_player_profile(201939)", the SDK
runs our function, sends the result back, and Claude continues. The SDK's
"tool runner" does that back-and-forth loop for us.

If Claude can't be reached (not signed in and no API key, network down, out of
credit...), the GM falls back to a plain template sentence, so the site never
breaks.
"""

import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Literal

import anthropic
from anthropic import beta_tool

from app.config import settings
from app.valuation.counter import Counter
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import STAR_PIE, TeamProfile, expected_deal, player_value
from app.valuation.trade import PlayerValue, TeamVerdict
from app.valuation.skill import CURRENT_SEASON, STARTER_MINUTES

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4  # a safety cap: Claude may look up at most a few players before answering
M = 1_000_000

SYSTEM_PROMPT = """\
You are the general manager of an NBA team. Another team's GM has proposed a \
trade, and you are replying to them directly, in first person, like a real GM \
on a phone call: confident, friendly, a bit of personality, no jargon.

Your front office has already run the numbers and the decision is final. You \
will be told whether you ACCEPT or DECLINE. Never change it or hint that you \
might.

If you decline and there is a counteroffer, end by proposing exactly that change, by \
name, as your own idea. If there is none, don't ask for anything else or suggest \
another deal.

Explain the decision in 2 to 4 sentences. Give the real reason: which player \
you value and why (age, contract, injury, position need, timeline for your team's direction). \
Call get_player_profile for a player when you need a fact about him. Only use \
facts from the verdict or from the tool: never invent stats, injuries or \
contract details. Only a player who leaves your team takes his contract off your \
books: one who joins you brings his contract with him. A draft pick is named by the team whose record decides where \
it lands: a bad team's pick is worth more, and nobody knows who it will become. \
"Least favorable of" several teams means the worst of their picks that year. \
"Top-5 protected" means the team sending the pick keeps it if it lands in the top five. \
"31-45 protected" is the same for a second-round pick. \
"Swap rights" mean the team getting them may trade its own pick that year for that one. \
"Better of" or "worse of" two picks means only one of them is sent, once it's known where they land. \
Talk about value in plain words, not raw dollar figures. Only call a contract long if \
"seasons_left" is 3 or more: it counts this season, so 1 means the deal ends this summer. \
If a short deal is a downside, the problem is the pay for what he gives you now, not the years. \
Plain text only, no lists or markdown.\
"""

NEEDED_BACK = {  # what a GM wants for his best young player or star (see trade.py)
    "player": "He's a good young player and draft picks don't replace him, so you want a player as good back, or a lot extra",
    "star": "He's a star in his prime and only another star replaces him, so you want a star back, or a lot extra",
}

DIRECTION_MEANING = {  # what each direction means, in words Claude can use
    "tanking": "losing on purpose for a high draft pick; only the future matters",
    "rebuilding": "building around young players; the future matters most",
    "selling": "trading veterans for future assets",
    "retooling": "staying competitive while getting younger",
    "buying": "adding players to make the playoffs this season",
    "contending": "trying to win the title soon",
    "all_in": "going for the title this season at any cost",
}


@dataclass
class GMReply:
    message: str
    source: Literal["ai", "fallback"]  # "ai" (Claude wrote it) or "fallback" (the template wrote it)


def gm_reply(
    gm_team: TeamProfile,
    verdict: TeamVerdict,
    players_in_trade: list[PlayerInputs],
    today: date,
    counter: Counter | None = None,
    ai_allowed: bool = True,
) -> GMReply:
    """The GM's answer to a trade: Claude's explanation, or the template if Claude fails."""
    if not settings.ai_gm_enabled or not ai_allowed:
        return GMReply(fallback_reply(verdict, counter), "fallback")
    try:
        return GMReply(_ask_claude(gm_team, verdict, players_in_trade, today, counter), "ai")
    # AnthropicError is the parent of every SDK error: API errors (network,
    # rate limits, no credit) and CredentialsError (not signed in, no key).
    except (anthropic.AnthropicError, AIGMError) as e:
        # Log the reason for us, but the visitor just gets the template answer.
        log.warning("AI GM unavailable, using fallback: %s", e)
        return GMReply(fallback_reply(verdict, counter), "fallback")


class AIGMError(Exception):
    """Claude answered, but not with something we can show (refused, cut off, empty)."""


def _ask_claude(
    gm_team: TeamProfile,
    verdict: TeamVerdict,
    players_in_trade: list[PlayerInputs],
    today: date,
    counter: Counter | None,
) -> str:
    # Claude may also look up the players the counteroffer brings in.
    added = [a for a in counter.you_add if isinstance(a, PlayerInputs)] if counter else []
    players_in_trade = players_in_trade + added
    players = {p.nba_player_id: p for p in players_in_trade}

    # The tool is defined INSIDE this function so it can see `players`, `gm_team`
    # and `today` for this one trade (a "closure").
    #
    # @beta_tool turns the function into a tool Claude can call. The SDK builds
    # the tool's description from the docstring and its input schema from the
    # type hints, so the docstring is written FOR CLAUDE: it's how Claude knows
    # what the tool does and when to use it.
    @beta_tool
    def get_player_profile(nba_player_id: int) -> str:
        """Look up one player in this trade: age, contract, injury outlook and
        projected skill by season, and his total value to your team.

        "available" is the percent of games he's expected to play. Around 76 is
        normal for a healthy player and it falls with age, so only a number
        well below that means he's hurt. "injury" is null if he's healthy. Its severity
        is minor (no lasting effect), moderate or major (misses extra games after he
        returns) or severe (also plays worse for good).

        "often_injured" is true for a player who has missed a lot of games over the years.

        "your_depth_at_his_position" is "crowded" if your team already has good players
        there, "thin" if it's short of them, or "normal".

        Args:
            nba_player_id: The player's id, from the trade verdict.
        """
        player = players.get(nba_player_id)
        if player is None:
            return json.dumps({"error": f"No player with id {nba_player_id} is in this trade."})
        return json.dumps(player_profile(player, gm_team, today))

    # With api_key=None the SDK finds credentials itself: the ANTHROPIC_API_KEY
    # environment variable, or your `ant auth login` sign-in.
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key or None,  # a blank ANTHROPIC_API_KEY= counts as none
        timeout=30.0,  # seconds; a visitor shouldn't wait longer than this
        max_retries=1,
    )
    runner = client.beta.messages.tool_runner(
        model=settings.anthropic_model,
        max_tokens=4000,
        output_config={"effort": "low"},  # a short explanation, not a hard problem
        system=SYSTEM_PROMPT,
        tools=[get_player_profile],
        max_iterations=MAX_TOOL_ROUNDS,
        messages=[{"role": "user", "content": _trade_brief(gm_team, verdict, players_in_trade, counter)}],
    )
    final = runner.until_done()  # runs the whole loop: Claude -> tool -> Claude -> ... -> answer

    if final.stop_reason != "end_turn":  # refused, hit max_tokens, or still wanted a tool
        raise AIGMError(f"stopped with {final.stop_reason}")
    text = "".join(block.text for block in final.content if block.type == "text").strip()
    if not text:
        raise AIGMError("empty answer")
    return text


def _trade_brief(
    gm_team: TeamProfile, verdict: TeamVerdict, players_in_trade: list[PlayerInputs], counter: Counter | None = None
) -> str:
    """The first message Claude sees: who it is, the trade, and the decision."""
    players = {p.name: p for p in players_in_trade}

    def item(pv: PlayerValue, arriving: bool) -> dict:
        # Say what the number means. With only a minus sign to go on, Claude sometimes
        # said a bad contract was leaving the team when it was arriving.
        if arriving:
            meaning = "joins your team, a plus" if pv.value >= 0 else "joins your team, a downside: you TAKE ON his contract"
        else:
            meaning = "leaves your team, a loss" if pv.value >= 0 else "leaves your team, a plus: you GET RID OF his contract"
        entry = {"name": pv.name, "value_to_you": round(pv.value), "meaning": meaning}
        if pv.name in players:  # draft picks have no id, so no profile to look up
            entry["nba_player_id"] = players[pv.name].nba_player_id
            # Without this, Claude said Draymond Green's expiring deal had "too many years".
            entry["seasons_left"] = len(players[pv.name].salaries)
        return entry

    direction = gm_team.direction.value
    brief = {
        "your_team": gm_team.abbreviation,
        "your_direction": f"{direction} ({DIRECTION_MEANING.get(direction, direction)})",
        "decision": "ACCEPT" if verdict.accepts else "DECLINE",
        "you_would_get": [item(p, arriving=True) for p in verdict.gets],
        "you_would_give": [item(p, arriving=False) for p in verdict.gives],
        "net_value_to_you": round(verdict.net),
        "minimum_net_to_accept": round(verdict.needs),
    }
    if verdict.best_given:
        brief["why_the_minimum_is_higher"] = (
            f"{verdict.best_given} is worth more to you than any one thing you'd get back, so you want extra for him"
        )
        if verdict.needed_back:
            brief["what_could_replace_him"] = NEEDED_BACK[verdict.needed_back]
    if verdict.just_joined:
        brief["you_just_got"] = f"You signed, extended, traded for or drafted {format_names(verdict.just_joined)} only months ago, so you want extra to move on"
    if verdict.crowding:
        brief["more_players_than_you_send"] = "Each extra player needs a roster spot and minutes, so you want a bit more to take them"
    if counter:
        # Only the changes: everything else in the offer stays the same.
        brief["counteroffer"] = {
            "they_add": [
                {"name": a.name, "nba_player_id": a.nba_player_id} if isinstance(a, PlayerInputs) else {"name": a.name}
                for a in counter.you_add
            ],
            "they_no_longer_send": [a.name for a in counter.you_keep],
            "they_drop_the_conditions_on": [p.plain_name for p in picks_without_conditions(counter)],
            "you_no_longer_send": [a.name for a in counter.they_keep],
        }
    return "Here is the proposed trade and your front office's verdict:\n" + json.dumps(brief, indent=2)


# ---------------------------------------------------------------------------
# TODO(you): the two functions below. See the task in the chat.
# ---------------------------------------------------------------------------


FIT_MATTERS = 1.5 * M  # smaller differences aren't worth mentioning


def position_need(player: PlayerInputs, gm_team: TeamProfile) -> str:
    """How much the GM's team needs his position, in one word for Claude."""
    fit = gm_team.fit.get(player.nba_player_id, 0.0)
    return "thin" if fit >= FIT_MATTERS else "crowded" if fit <= -FIT_MATTERS else "normal"


def player_profile(player: PlayerInputs, gm_team: TeamProfile, today: date) -> dict:
    """What the GM can learn about one player: a JSON-ready dict (plain str/int/float/list/dict values)."""

    value = round(player_value(player, gm_team, today))

    seasons = []

    for i in range(len(player.skills)):
        season = CURRENT_SEASON + i
        skill = round(player.skills[i], 3)
        level = "star" if skill >= STAR_PIE else "starter" if skill >= 0.10 else "rotation" if skill >= 0.07 else "bench"
        available = round(player.availability[i] * 100)
        salary = player.salaries.get(season)

        if salary is None:
            break

        seasons.append({"season":season, "skill": skill, "level": level, "available": available, "salary": salary,})
    
    return {
        "name": player.name,
        "age": player.age,
        "position": player.position,
        "your_depth_at_his_position": position_need(player, gm_team),
        "seasons_left": len(player.salaries),  # counting this one
        # he could earn more elsewhere, so nothing from that season on counts in his value
        "expected_to_opt_out_of_season": expected_deal(player).opts_out,
        "restricted_free_agent_after": player.restricted,  # his team can match any offer
        "often_injured": player.durability < 0.9,
        "injury": {
            "type": player.injury.injury_type,
            "severity": player.injury.severity.value,
            "expected_return": player.injury.expected_return.isoformat() if player.injury.expected_return else "unknown",
        } if player.injury else None,
        "minutes_per_game": round(player.minutes_share * STARTER_MINUTES),
        "value_to_your_team": value,
        "seasons": seasons,
        "cutting_salary": gm_team.cutting_salary,
        "star_hunting": gm_team.star_hunting,
    }


def format_names(names: list[str]) -> str:
    if len(names) > 2:
        return f"{', '.join(names[:-1])}, and {names[-1]}"

    if len(names) == 2:
        return f"{names[0]} and {names[1]}"

    return names[0] if names else ""


def picks_without_conditions(counter: Counter) -> list[PickInputs]:
    """The picks you offered with a condition, that they want outright."""
    offered = {a.pick_id for a in counter.you_keep if isinstance(a, PickInputs)}
    return [a for a in counter.you_add if isinstance(a, PickInputs) and a.pick_id in offered]


def counter_sentence(counter: Counter) -> str:
    """The counteroffer in one plain sentence, for when Claude isn't available.

    Examples:
        "If you add the GSW 2029 first-round pick, we have a deal."
        "If you send Moses Moody instead of Al Horford, we have a deal."
        "If you let us keep Micah Potter, we have a deal."
    """

    def names(assets: list[PlayerInputs | PickInputs]) -> str:
        return format_names([f"the {a.name}" if isinstance(a, PickInputs) else a.name for a in assets])

    unlocked = picks_without_conditions(counter)
    add = [a for a in counter.you_add if a not in unlocked]
    unlocked_ids = {p.pick_id for p in unlocked}
    keep = [a for a in counter.you_keep if getattr(a, "pick_id", None) not in unlocked_ids]

    changes = []
    if add and keep:
        changes.append(f"send {names(add)} instead of {names(keep)}")
    elif add:
        changes.append(f"add {names(add)}")
    if unlocked:
        changes.append(f"send {names(unlocked)} with no conditions")
    if counter.they_keep:
        changes.append(f"let us keep {names(counter.they_keep)}")
    return f"If you {' and '.join(changes)}, we have a deal."


def fallback_reply(verdict: TeamVerdict, counter: Counter | None) -> str:
    """The template answer, plus the counteroffer if there is one."""
    answer = fallback_explanation(verdict)
    return f"{answer} {counter_sentence(counter)}" if counter else answer


def fallback_explanation(verdict: TeamVerdict) -> str:
    """The GM's answer without Claude: a plain sentence or two built from the verdict's numbers."""

    gets_formatted = format_names([player.name for player in verdict.gets])
    gives_formatted = format_names([player.name for player in verdict.gives])
    amount = f"${abs(verdict.net) / M:.1f}M"  # e.g. "$25.7M"; the sentence says gain or cost

    if verdict.accepts:

        if not verdict.gets:
            # salary dump: happy to move the players we give away
            return f"Deal. We're happy to move {gives_formatted}; clearing that contract is worth {amount} to us."
        
        if not verdict.gives:
            # a free player
            return f"Deal. Getting {gets_formatted} for nothing is worth {amount} to us."
        
        # normal accept: what we get is worth more than what we give
        return f"Deal. Getting {gets_formatted} is worth {amount} more to us than {gives_formatted}."

    if not verdict.gets:
        
        # decline, nothing back
        return f"We'll pass. We'd be giving up {gives_formatted} and getting nothing back."
    
    if not verdict.gives:
        
        # decline a free player: his contract costs more than he's worth to us
        return f"We'll pass, even for free. Taking on {gets_formatted} would cost us {amount} in value."
    
    if verdict.net >= 0 and verdict.just_joined:

        # the pieces add up, but we aren't ready to give up on someone we just got
        return f"We'll pass. We only just committed to {format_names(verdict.just_joined)}, so it would take more than this."

    if verdict.net >= 0 and verdict.best_given:

        # the pieces add up, but we'd lose the best player in the deal
        return f"We'll pass. It adds up on paper, but we'd be losing the best player in the deal, so we need more for {verdict.best_given}."

    if verdict.net >= 0:

        # a gain, but too small to bother
        return f"We'll pass. Getting {gets_formatted} for {gives_formatted} doesn't help us enough."

    # normal decline: we'd lose value
    return f"We'll pass. Giving up {gives_formatted} for {gets_formatted} would cost us {amount} in value."
