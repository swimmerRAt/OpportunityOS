from opportunity_os.fixtures import load_demo

def test_demo_is_synthetic_profile():
    assert load_demo()["profile"]["synthetic"] is True

def test_event_references():
    data = load_demo()
    assert all(e["opportunity_id"] in {o["id"] for o in data["opportunities"]}
               for e in data["events"])
