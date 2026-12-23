"""The team lens: what is a player worth to THIS team?

One formula, 30 different answers. Every team sees the same player (same
skill, injuries and contract); teams differ in which seasons they care about:

    value to team = sum over his contract seasons of
                    (season weight * on-court value  -  cost weight * salary)
                    * fraction of the season left

- Season weights come from the team's direction. A contender weights this
  season heavily; a tanking team barely cares about it and wants 2029.
- Salary is NOT weighted by season: money spent is money spent, whatever
  the team's plans. Every team counts it at SALARY_WEIGHT, and a
  cutting_salary team counts it extra.
- A star_hunting team pays a bit extra for stars.
- A season with an option only counts if it's likely to happen (see expected_deal).
- A star is still worth something after his contract ends (see keep_value), and
  so is a player coming off his rookie deal (see restricted_value).
- A player is worth more to a team that's thin at his position (see fit_value).
"""

from dataclasses import dataclass, field
from datetime import date

from app.models import ContractOption, TeamDirection
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON, STARTER_MINUTES
from app.valuation.value import CAP_GROWTH, on_court_value, season_fraction_left

# How much each team direction cares about on-court value in each season.
# Position 0 = this season (2026-27), 1 = next season, and so on.
# 1.0 = "a normal amount". Starting guesses: change them if they feel wrong.
# Contenders still care about later years: with weights falling to 0.5, Oklahoma
# City gave up Chet Holmgren (24) for LeBron James (42).
# At 2.0 for this season, all-in Golden State gave up a first-round pick and Moses
# Moody for half a season of Ty Jerome.
SEASON_WEIGHTS = {
    TeamDirection.TANKING:    [0.1, 0.4, 0.8, 1.0, 1.0, 1.0],
    TeamDirection.REBUILDING: [0.3, 0.6, 0.9, 1.0, 1.0, 1.0],
    TeamDirection.SELLING:    [0.5, 0.8, 1.0, 1.0, 0.9, 0.9],
    TeamDirection.RETOOLING:  [0.8, 1.0, 1.0, 0.9, 0.8, 0.8],
    TeamDirection.BUYING:     [1.2, 1.1, 1.0, 0.9, 0.8, 0.8],
    TeamDirection.CONTENDING: [1.4, 1.2, 1.0, 0.9, 0.8, 0.8],
    TeamDirection.ALL_IN:     [1.7, 1.3, 0.8, 0.6, 0.5, 0.4],
}

# A dollar of salary hurts less than a dollar of play helps. Most teams are over
# the salary cap, so dumping a star's $57M doesn't let them go buy another star.
# At 1.0 the model gave Booker and Mitchell away for free. cap-lab found the same
# when it fitted its weights to real trades: teams care much less about money.
SALARY_WEIGHT = 0.7
CUTTING_SALARY_COST = 1.4  # a cutting_salary team feels each dollar 1.4 times as much
STAR_PIE = 0.17  # projected skill that counts as a star: about the top 40 players
STAR_HUNTING_BONUS = 1.25  # a star_hunting team values a star's play 25% more

# After a contract ends, the team can offer its own star more than anyone else can,
# or trade him first. Role players get paid what they're worth, so keeping one
# gains nothing. But no salary can go above the max, so a star is always a bargain.
MAX_SALARY = 58_000_000  # about 35% of the 2026-27 cap; grows with the cap
KEEP_CHANCE = 0.6  # how likely the team is to keep him, or get his value back in a trade


# When a first-round pick's rookie deal ends, he's a restricted free agent: his team
# can match any offer, so it usually keeps him. Without this, Orlando gave up Anthony
# Black (23, a starter) for Scotty Pippen Jr. and a second-round pick.
# He gets a raise, so most of his play is paid for. The 20% left over is judgment.
RESTRICTED_SHARE = 0.2
RESTRICTED_SEASONS = 4  # a usual second contract
# His max is lower than a veteran's: usually 25% of the cap, not 35%. So a young star is
# a bigger bargain on his second contract than an older star is on his next one.
ROOKIE_MAX_SALARY = 41_000_000


# A team never pays to get rid of someone who's been there this long. Without this, Golden
# State was happy to lose Draymond Green (there since 2012), because his stats don't earn his
# $27.7M. Other teams still see the usual price. Judgment: we tested two-man chemistry
# instead, and only 10% of it lasted into the next season (25% for the most-used pairs).
LOYALTY_YEARS = 8
LOYALTY_MINUTES = 20  # a night. Nobody is loyal to a player who barely plays, like Jonathan Isaac in Orlando


@dataclass
class TeamProfile:
    """What the lens needs to know about a team (plain data, no database)."""

    abbreviation: str
    direction: TeamDirection
    cutting_salary: bool = False
    star_hunting: bool = False
    payroll: int = 0  # this season's salaries, for the NBA's trade rules (salary_rules.py)
    wins: int = 0  # this season so far, for predicting draft spots (picks.py)
    losses: int = 0
    fit: dict[int, float] = field(default_factory=dict)  # {player id: dollars}, from roster_fit.py
    long_time: frozenset[int] = frozenset()  # ids of players who've been here LOYALTY_YEARS or more

    @property
    def cost_weight(self) -> float:
        return SALARY_WEIGHT * (CUTTING_SALARY_COST if self.cutting_salary else 1.0)


def team_on_court_value(
    skill: float, available: float, team: TeamProfile, minutes_share: float = 1.0, years_ahead: int = 0
) -> float:
    """on_court_value, plus the star_hunting bonus when it applies."""
    value = on_court_value(skill, available, minutes_share, years_ahead)
    if team.star_hunting and skill >= STAR_PIE:
        value *= STAR_HUNTING_BONUS
    return value


def keep_value(on_court: float, years_ahead: int) -> float:
    """What a season AFTER a player's contract is worth, before the season weight.

    Example, 3 years ahead, when the max salary is about $70M:
        superstar worth $120M a season -> 0.6 * (120M - 70M) = +$30M
        starter worth $15M a season    -> 0 (he'd be paid about $15M)
    """
    max_salary = MAX_SALARY * CAP_GROWTH**years_ahead
    return KEEP_CHANCE * max(on_court - max_salary, 0.0)


def restricted_value(on_court: float, years_ahead: int) -> float:
    """What a season after a ROOKIE deal is worth, before the season weight.

    Up to the max he can be paid, a small share of his play is left over. Play above
    the max can't be paid for, so it counts like any star's (see keep_value).

    Examples, 3 years ahead, when his max salary is about $50M:
        starter worth $15M a season -> 0.2 * 15M = +$3M
        star worth $70M a season    -> 0.2 * 50M + 0.6 * (70M - 50M) = +$22M
    """
    max_salary = ROOKIE_MAX_SALARY * CAP_GROWTH**years_ahead
    return RESTRICTED_SHARE * min(on_court, max_salary) + KEEP_CHANCE * max(on_court - max_salary, 0.0)


@dataclass
class SeasonValue:
    """One season's part of a player's value to a team, in dollars. The parts add up to it."""

    season: int
    play: float = 0.0  # while he's under contract
    salary: float = 0.0  # zero or below
    after: float = 0.0  # a season after his contract: the chance to keep him


def value_to_team(
    skills: list[float],
    availability: list[float],
    salaries: dict[int, int],
    today: date,
    team: TeamProfile,
    minutes_share: float = 1.0,
    restricted: bool = False,
    guaranteed: dict[int, int] | None = None,
) -> float:
    """A player's total value to one team, in dollars: all the parts from season_values()."""
    parts = season_values(skills, availability, salaries, today, team, minutes_share, restricted, guaranteed)
    return sum(s.play + s.salary + s.after for s in parts)


def season_values(
    skills: list[float],
    availability: list[float],
    salaries: dict[int, int],
    today: date,
    team: TeamProfile,
    minutes_share: float = 1.0,
    restricted: bool = False,
    guaranteed: dict[int, int] | None = None,
) -> list[SeasonValue]:
    """A player's value to one team, season by season (the formula at the top).

    skills and availability are lists starting at CURRENT_SEASON; salaries is
    {season: salary}. Seasons after the contract only count for stars (keep_value)
    and, if restricted, for players coming off a rookie deal (restricted_value).
    A player with no contract at all is worth 0.

    guaranteed is {season: dollars} for later seasons that aren't fully guaranteed. If he
    isn't worth his salary, the team waives him first and only owes that part. Kristaps
    Porzingis is owed $3M of his $20.5M in 2027-28, so that year can't hurt much.

    Example, today = Oct 1 (before the season, so fraction left = 1.0),
    one season: skill 0.20, fully available, $50M salary:
        on-court value = $120M
        contending team (weight 1.4):  1.4 * 120M - 0.7 * 50M = +$133M
        tanking team    (weight 0.1):  0.1 * 120M - 0.7 * 50M = -$23M
    """
    if not salaries:
        return []
    last_season = max(salaries)
    parts = []

    for i, (skill, available) in enumerate(zip(skills, availability)):
        season = CURRENT_SEASON + i
        weight = SEASON_WEIGHTS[team.direction][i]
        on_court = team_on_court_value(skill, available, team, minutes_share, i)

        if season > last_season:
            on_second_contract = restricted and season <= last_season + RESTRICTED_SEASONS
            after = restricted_value(on_court, i) if on_second_contract else keep_value(on_court, i)
            parts.append(SeasonValue(season, after=weight * after))
            continue
        if season not in salaries:
            continue

        cost = salaries[season] * team.cost_weight
        fraction_left = season_fraction_left(season, today)

        play = weight * on_court
        if guaranteed and season > CURRENT_SEASON and season in guaranteed:
            owed = guaranteed[season] * team.cost_weight
            if play - cost < -owed:  # cheaper to waive him
                play, cost = 0.0, owed

        parts.append(SeasonValue(season, play * fraction_left, -cost * fraction_left))

    return parts


# Two typical buyers: one that wants to win now, one that wants the future.
BUYERS = [
    TeamProfile("NOW", TeamDirection.BUYING),
    TeamProfile("FUT", TeamDirection.REBUILDING),
]
RESALE_SHARE = 0.7  # the share of the market price a GM can count on getting

# Every team wants promising young players, rebuilding ones most of all, so a GM can count
# on the full price. Without this, Alex Sarr (21) was worth $44M to Golden State but only
# $29M to rebuilding Washington, which gave him up for a salary dump and two firsts.
# The ages are judgment.
YOUNG_RESALE_SHARE = {23: 1.0, 24: 0.85}  # 23 or younger, then 24; from 25 on it's RESALE_SHARE


def resale_share(age: int) -> float:
    """The share of the market price a GM can count on getting for a player this old."""
    return YOUNG_RESALE_SHARE.get(max(age, min(YOUNG_RESALE_SHARE)), RESALE_SHARE)

# A GM doesn't pay full price for what a player might do in his 30s, years from now.
# The age curve gives the likely decline, but not the risk of a sudden one. Without
# this, Houston gave up Sengun (24), Eason and two firsts for Donovan Mitchell (30),
# mostly for his seasons at 32 to 34.
# This is judgment: our stats only cover three seasons, too few to measure it.
RISKY_AGE = 32
RISK_PER_YEAR = 0.1


def certainty(age_now: int, years_ahead: int) -> float:
    """How much of a future season's play a GM is willing to pay for.

    It loses 10% for each year ahead at which he'll be 32 or older. This season always
    counts in full, because everyone can see how good he is now.

    Examples:
        age 24, 5 years ahead -> 1.0 (he'll be 29)
        age 30, 1 year ahead  -> 1.0 (31)
        age 30, 4 years ahead -> 0.7 (34, his third season at 32 or older)
        age 38, 2 years ahead -> 0.8
    """
    risky_years = min(age_now + years_ahead - RISKY_AGE + 1, years_ahead)
    return 1.0 - RISK_PER_YEAR * max(risky_years, 0)


# Rosters change, so today's depth chart says less about each later season. Judgment.
FIT_FADE = 0.5


def can_count_on(player: PlayerInputs) -> list[float]:
    """The share of each season a GM is willing to pay for: his health and his age."""
    return [a * player.durability * certainty(player.age, i) for i, a in enumerate(player.availability)]


@dataclass
class Deal:
    """The part of a contract a team can plan on, once the options are settled."""

    salaries: dict[int, int]
    guaranteed: dict[int, int]
    opts_out: int | None = None  # the season he's expected to walk away from


def expected_deal(player: PlayerInputs) -> Deal:
    """Work out which option seasons will really happen.

    - His option: he leaves if he could earn more elsewhere, up to the max salary. So his
      team never gets a bargain year, but it does get stuck with a bad one.
    - The team's option: it can drop the season for free, just like one with $0 guaranteed.

    Example: Ty Jerome can opt out of $9.7M in 2027-28, when his play is worth about $24M.
    He'll leave, so a team trading for him only gets the rest of this season. Without this,
    Houston gave up the best of three 2029 firsts for him.
    """
    salaries, guaranteed = dict(player.salaries), dict(player.guaranteed)
    available = can_count_on(player)
    for season, who in sorted(player.options.items()):
        i = season - CURRENT_SEASON
        if i <= 0 or season not in salaries:  # this season's options are already settled
            continue
        if who is ContractOption.TEAM:
            guaranteed.setdefault(season, 0)
            continue
        worth = on_court_value(player.skills[i], available[i], player.minutes_share, i)
        if min(worth, MAX_SALARY * CAP_GROWTH**i) > salaries[season]:
            return Deal({s: pay for s, pay in salaries.items() if s < season}, guaranteed, opts_out=season)
    return Deal(salaries, guaranteed)


def fit_value(player: PlayerInputs, team: TeamProfile, today: date) -> float:
    """What the team's need at his position adds or takes away while he's under contract.

    Example: a guard on a crowded team (-$4M a season), 2 full seasons left, weights 2.0 and 1.3
        -> -4M * 2.0 + -4M * 0.5 * 1.3 = -$10.6M
    """
    fit = team.fit.get(player.nba_player_id, 0.0)
    seasons = expected_deal(player).salaries if fit else {}
    total = 0.0
    for i, weight in enumerate(SEASON_WEIGHTS[team.direction]):
        season = CURRENT_SEASON + i
        if season in seasons:
            total += fit * FIT_FADE**i * weight * season_fraction_left(season, today)
    return total


@dataclass
class PlayerPrice:
    """What a player is worth to a team, still in pieces (explain.py shows them)."""

    seasons: list[SeasonValue]
    fit: float
    market: float  # what the best typical buyer would pay
    share: float  # resale_share(): how much of that a GM can count on
    loyal: bool = False  # a long-time regular on this team, so he never counts as less than $0

    @property
    def own(self) -> float:
        """What he's worth to this team if it keeps him."""
        return sum(s.play + s.salary + s.after for s in self.seasons) + self.fit

    @property
    def resale(self) -> float:
        """What the team can count on if it trades him on: a bit worse than the market price.

        For a bad contract that means paying a bit more than the going rate to lose it.
        """
        return self.market * self.share if self.market > 0 else self.market / self.share

    @property
    def value(self) -> float:
        usual = max(self.own, self.resale)
        return max(usual, 0.0) if self.loyal else usual


def player_value(player: PlayerInputs, team: TeamProfile, today: date) -> float:
    """What a player is worth to a team in a trade: the number judge_trade() uses."""
    return player_price(player, team, today).value


def player_price(player: PlayerInputs, team: TeamProfile, today: date) -> PlayerPrice:
    """A player's value to a team, with the pieces it's made of.

    Usually that's value_to_team() plus fit_value(). But a team that has no use for him can still
    trade him to a team that does, so he's never worth less than resale_share() of
    what a typical buyer would pay: 70% for most players, all of it for young ones.

    Example: Lauri Markkanen on tanking Utah. On the court he doesn't help them,
    so value_to_team() is negative. Without resale value Utah would give him away.

    It works the same way for a bad contract: a team never has to pay much more than the
    going rate to lose one. Without this, Sacramento added its 2027 lottery pick to
    get rid of Keegan Murray: the market had him at -$11M, but a tanking team felt -$30M.

    Example: market -$11M, share 70% -> never worse than -$16M
    """
    # Salary isn't discounted: the team owes it however he plays.
    available = can_count_on(player)
    deal = expected_deal(player)

    def seasons_for(t: TeamProfile) -> list[SeasonValue]:
        return season_values(
            player.skills,
            available,
            deal.salaries,
            today,
            t,
            player.minutes_share,
            player.restricted,
            deal.guaranteed,
        )

    market = max(sum(s.play + s.salary + s.after for s in seasons_for(buyer)) for buyer in BUYERS)
    return PlayerPrice(
        seasons_for(team),
        fit_value(player, team, today),
        market,
        resale_share(player.age),
        loyal=player.nba_player_id in team.long_time and player.minutes_share * STARTER_MINUTES >= LOYALTY_MINUTES,
    )
