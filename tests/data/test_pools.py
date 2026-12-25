"""Tests for the pool configuration loader and scope helpers."""

import textwrap

import pytest

from scoutai.data.pools import (
    DEFAULT_POOLS_PATH,
    Competition,
    Pool,
    PoolConfigError,
    PoolSet,
    load_pools,
)


def write_config(tmp_path, body):
    path = tmp_path / "pools.yaml"
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


MINIMAL = """
version: 1
min_minutes: 900
pools:
  men:
    label: "Men"
    gender: male
    competitions:
      - competition_id: 2
        season_id: 27
        competition_name: "Premier League"
        season_name: "2015/2016"
"""


def test_real_config_has_two_pools_and_nine_competitions():
    pools = load_pools()
    assert set(pools.pools) == {"men_club_2015_16", "women_club_2023_24"}
    assert pools.min_minutes == 900
    assert len(pools.match_keys) == 9
    assert len(pools.pool("men_club_2015_16").competitions) == 4
    assert len(pools.pool("women_club_2023_24").competitions) == 5


def test_real_config_pool_for_and_genders():
    pools = load_pools()
    assert pools.pool_for(2, 27) == "men_club_2015_16"
    assert pools.pool_for(49, 107) == "women_club_2023_24"
    assert pools.pool_for(9, 281) is None  # Bundesliga men is out of scope
    assert pools.pool("men_club_2015_16").gender == "male"
    assert pools.pool("women_club_2023_24").gender == "female"


def test_real_config_path_is_project_relative():
    assert DEFAULT_POOLS_PATH.name == "pools.yaml"
    assert DEFAULT_POOLS_PATH.parent.name == "configs"
    assert DEFAULT_POOLS_PATH.is_file()


def test_nwsl_calendar_season_is_in_women_pool():
    pools = load_pools()
    nwsl = next(c for c in pools.pool("women_club_2023_24").competitions if c.competition_id == 49)
    assert nwsl.season_name == "2023"


def test_contains_accepts_string_ids():
    pool = Pool(
        name="p",
        label="P",
        gender="male",
        competitions=(Competition(2, 27, "Premier League", "2015/2016"),),
    )
    assert pool.contains("2", "27") is True
    assert pool.contains(2, 26) is False


def test_competition_key_and_str():
    competition = Competition(182, 281, "Liga F", "2023/2024")
    assert competition.key == (182, 281)
    assert str(competition) == "Liga F 2023/2024 (182/281)"


def test_pool_set_pool_lookup_rejects_unknown_name():
    pools = load_pools()
    with pytest.raises(PoolConfigError, match="unknown pool"):
        pools.pool("men_club_2016_17")


def test_pool_set_constructed_directly():
    pool = Pool("p", "P", "female", (Competition(1, 2, "A", "b"),))
    pools = PoolSet(min_minutes=900, pools={"p": pool})
    assert pools.pool_for(1, 2) == "p"
    assert pools.match_keys == frozenset({(1, 2)})


def test_loads_minimal_config(tmp_path):
    pools = load_pools(write_config(tmp_path, MINIMAL))
    assert pools.min_minutes == 900
    assert list(pools.pools) == ["men"]


def test_missing_file_raises(tmp_path):
    with pytest.raises(PoolConfigError, match="not found"):
        load_pools(tmp_path / "nope.yaml")


def test_top_level_must_be_mapping(tmp_path):
    path = write_config(tmp_path, "- just\n- a list\n")
    with pytest.raises(PoolConfigError, match="top level"):
        load_pools(path)


@pytest.mark.parametrize("value", ["0", "-5", "abc", "true", "9.5"])
def test_min_minutes_must_be_positive_int(tmp_path, value):
    path = write_config(tmp_path, MINIMAL.replace("min_minutes: 900", f"min_minutes: {value}"))
    with pytest.raises(PoolConfigError, match="min_minutes"):
        load_pools(path)


def test_pools_must_be_non_empty(tmp_path):
    path = write_config(tmp_path, "min_minutes: 900\npools: {}\n")
    with pytest.raises(PoolConfigError, match="non-empty"):
        load_pools(path)


def test_pool_gender_must_be_known(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace("gender: male", "gender: mixed"))
    with pytest.raises(PoolConfigError, match="gender"):
        load_pools(path)


def test_pool_competitions_must_be_non_empty(tmp_path):
    body = MINIMAL[: MINIMAL.index("    competitions:")] + "    competitions: []\n"
    with pytest.raises(PoolConfigError, match="competitions"):
        load_pools(write_config(tmp_path, body))


def test_competition_id_must_be_integer(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace("competition_id: 2", 'competition_id: "2"'))
    with pytest.raises(PoolConfigError, match="competition_id"):
        load_pools(path)


def test_competition_id_rejects_bool(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace("season_id: 27", "season_id: true"))
    with pytest.raises(PoolConfigError, match="season_id"):
        load_pools(path)


def test_competition_name_must_be_string(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace('competition_name: "Premier League"', "competition_name: 12"))
    with pytest.raises(PoolConfigError, match="competition_name"):
        load_pools(path)


def test_pool_label_is_required(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace('    label: "Men"\n', ""))
    with pytest.raises(PoolConfigError, match="label"):
        load_pools(path)


def test_pool_spec_must_be_a_mapping(tmp_path):
    path = write_config(tmp_path, "min_minutes: 900\npools:\n  men: not-a-mapping\n")
    with pytest.raises(PoolConfigError, match="must be a mapping"):
        load_pools(path)


def test_duplicate_competition_season_across_pools_raises(tmp_path):
    body = MINIMAL + """
  women:
    label: "Women"
    gender: female
    competitions:
      - competition_id: 2
        season_id: 27
        competition_name: "Premier League"
        season_name: "2015/2016"
"""
    with pytest.raises(PoolConfigError, match="declared in both"):
        load_pools(write_config(tmp_path, body))


def test_pool_name_must_be_non_empty_string(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace("  men:", '  "":'))
    with pytest.raises(PoolConfigError, match="pool names"):
        load_pools(path)
