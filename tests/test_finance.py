from rce.underwrite.finance import co2_landlord_share, evaluate, per_unit_cap, rules
from tests.test_world import flat


def test_eligible_costs_fall_with_the_number_of_flats():
    assert per_unit_cap(1, [60000, 30000, 15000]) == 60000
    assert per_unit_cap(10, [60000, 30000, 15000]) == 60000 + 5 * 30000 + 4 * 15000


def test_co2_split_tiers():
    r = rules()
    assert co2_landlord_share(10, r) == 0.0
    assert co2_landlord_share(40, r) == 0.6
    assert co2_landlord_share(60, r) == 0.95


def test_rent_increase_is_capped_per_square_metre():
    b = flat(rent_eur_m2=6.0)
    c = evaluate(b, ("facade",), {"facade": 2_000_000.0}, rules(), use_consumption=False)
    assert c.rent_increase_year <= 2.0 * 12 * b.living_area + 1e-6


def test_heat_pump_subsidy_and_low_efficiency_rule():
    b = flat()
    cur, old = rules(), rules("outdated")
    cost = {"heat_pump": 150_000.0}
    c_now = evaluate(b, ("heat_pump",), cost, cur, use_consumption=False)
    c_old = evaluate(b, ("heat_pump",), cost, old, use_consumption=False)
    assert c_old.subsidy > c_now.subsidy  # the efficiency bonus is gone and caps are lower
    assert c_now.spf < cur["modernisation_rent"]["heat_pump_min_spf"]  # an uninsulated building: inefficient heat pump


def test_outdated_rules_do_not_change_the_current_set():
    before = rules()["subsidy"]["heating_rate_landlord"]
    rules("outdated")
    assert rules()["subsidy"]["heating_rate_landlord"] == before


def test_doing_nothing_is_worth_nothing():
    c = evaluate(flat(), (), {}, rules())
    assert c.capex == 0 and abs(c.npv) < 1e-6
