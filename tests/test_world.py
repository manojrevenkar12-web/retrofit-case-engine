from rce.world.building import MEASURES, Building, build_portfolio, consumption, demand, energy_class, packages, prebound, true_costs
from rce.world.documents import documents


def flat(**kw):
    base = dict(
        id="X",
        region="berlin",
        year_built=1965,
        age_class="1958-1968",
        units=10,
        floors=4,
        living_area=700.0,
        heating="gas",
        heating_age=15,
        rent_eur_m2=8.0,
        done={"facade": False, "roof": False, "basement": False, "windows": False},
    )
    return Building(**(base | kw))


def test_each_measure_lowers_demand():
    b = flat()
    base = demand(b)["final_kwh_m2"]
    for m in MEASURES:
        assert demand(b, (m,))["final_kwh_m2"] < base


def test_heat_pump_works_better_in_an_insulated_building():
    b = flat()
    assert demand(b, ("facade", "roof", "windows", "heat_pump"))["spf"] > demand(b, ("heat_pump",))["spf"]


def test_prebound_effect_lowers_measured_use_of_poor_buildings():
    assert prebound(250) < prebound(120) <= 1.05
    b = flat()
    assert consumption(b) < demand(b)["final_kwh"]


def test_packages_skip_what_is_done_and_heat_pumps_on_district_heating():
    b = flat(done={"facade": True, "roof": False, "basement": False, "windows": True})
    assert all("facade" not in p and "windows" not in p for p in packages(b))
    assert all("heat_pump" not in p for p in packages(flat(heating="district")))
    assert () in packages(b)


def test_classes_are_on_the_certificate_scale():
    assert energy_class(1.25 * 40) == "A"
    assert energy_class(1.25 * 260) == "H"


def test_portfolio_and_costs_are_deterministic():
    a, b = build_portfolio(3), build_portfolio(3)
    assert [x.id for x in a] == [x.id for x in b]
    assert true_costs(a[0], ("roof",), 3) == true_costs(b[0], ("roof",), 3)


def test_documents_carry_the_usual_traps():
    kinds = {}
    for b in build_portfolio(4):
        for d in documents(b, 4):
            for f, s in d.shows.items():
                kinds.setdefault((d.kind, f), set()).add(s.unit)
    assert "m² AN" in kinds[("energy_certificate", "living_area")]
    assert {"m³ gas", "kWh"} <= kinds[("utility_bills", "annual_kwh")]
    assert "m² BGF" in kinds[("floor_plan", "living_area")]
