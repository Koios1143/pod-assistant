from datetime import datetime, timezone

from pod_assistant import reminders as r

UTC = datetime(2026, 12, 8, 2, 20, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 8, 10, 20)


def test_city_time_is_answered_with_the_difference_from_taiwan():
    assert r.world_time("東京現在幾點", UTC) == "東京現在是 12/08 11:20（星期二，比台灣快 1 小時）。"
    assert r.world_time("紐約現在幾點？", UTC) == "紐約現在是 12/07 21:20（星期一，比台灣慢 13 小時）。"
    assert r.world_time("倫敦時間", UTC).startswith("倫敦現在是 12/08 02:20")


def test_other_questions_about_a_city_are_not_taken():
    assert r.world_time("東京鐵塔在哪", UTC) is None
    assert r.world_time("東京天氣", UTC) is None


def test_days_until_a_holiday_or_date_rolls_to_next_year_when_passed():
    assert r.days_until("離聖誕節還有幾天", NOW) == "離聖誕節（2026/12/25，星期五）還有 17 天。"
    assert "2027/02/14" in r.days_until("離情人節還有幾天", NOW)
    assert r.days_until("離 12/31 還有幾天", NOW) == "離 12/31（2026/12/31，星期四）還有 23 天。"
    assert r.days_until("離考試還有幾天", NOW) is None
