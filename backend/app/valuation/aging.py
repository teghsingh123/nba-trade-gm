"""How good will a player be in future seasons? The age curve.

skill_rating() says how good a player is now. A trade also needs the next few
seasons of his contract: young players improve, players around 27-28 hold
steady, and players in their 30s decline, faster each year.

AGE_CHANGE says how much PIE changes during one year at each age. These are
starting guesses on the PIE scale (average ~0.10, MVP level ~0.20). Later
you can tune them by testing against real past seasons.

Ages 22 and under were tuned that way, on seasons since 2017. At +0.008 a year, players
of 20 and 21 went on to be worth about 40% more than we expected, even counting the
ones who left the league. Ages 23 and 24 were already right.
"""

from datetime import date

# Change in PIE over the year a player spends at this age.
# Ages below/above the table use the first/last entry.
AGE_CHANGE = {
    21: +0.012,
    22: +0.010,
    23: +0.006,
    24: +0.004,
    25: +0.003,
    26: +0.001,
    27: 0.0,
    28: 0.0,
    29: -0.002,
    30: -0.004,
    31: -0.006,
    32: -0.008,
    33: -0.010,
    34: -0.012,
    # From 35 on this is judgment, not measurement: our data has only 17 such
    # players, and the ones who declined fastest left the league and aren't in it.
    35: -0.015,
    36: -0.019,
    37: -0.023,
    38: -0.027,
    39: -0.031,
    40: -0.035,
}

FLOOR_SKILL = 0.0  # nobody projects below this (PIE near 0 = out of the league)


def age_in_season(birth_date: date, season: int) -> int:
    """A player's age for a season: his age on Feb 1 of that season.

    The NBA uses Feb 1 too. season 2026 (2026-27) -> age on Feb 1, 2027.
    """
    feb_1 = date(season + 1, 2, 1)
    had_birthday = (feb_1.month, feb_1.day) >= (birth_date.month, birth_date.day)
    return feb_1.year - birth_date.year - (0 if had_birthday else 1)


def age_change(age: int) -> float:
    """Look up AGE_CHANGE, using the nearest end of the table for very young/old ages."""
    youngest, oldest = min(AGE_CHANGE), max(AGE_CHANGE)
    return AGE_CHANGE[min(max(age, youngest), oldest)]


def project_skill(skill_now: float, age_now: int, seasons: int) -> list[float]:
    """Skill for this season and the next ones: a list of `seasons` numbers.

    The first number is skill_now (this season). Each next number is the one
    before plus age_change() for the age he was during that year.

    Example: skill_now=0.150, age_now=33, seasons=3
        -> [0.150, 0.140, 0.128]   (0.150 - 0.010 at 33, then - 0.012 at 34)
    """
    skills = [skill_now]
    age = age_now

    for _ in range(seasons - 1):
        new_skill = skills[-1] + age_change(age)

        new_skill = max(FLOOR_SKILL, new_skill)

        skills.append(new_skill)

        age += 1

    return skills


