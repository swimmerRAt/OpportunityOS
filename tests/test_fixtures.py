from opportunity_os.fixtures import load_demo

def test_demo_is_synthetic_profile():
    assert load_demo()["profile"]["synthetic"] is True

def test_event_references():
    data = load_demo()
    assert all(e["opportunity_id"] in {o["id"] for o in data["opportunities"]}
               for e in data["events"])

def test_demo_event_opportunity_matches_student_year():
    data = load_demo()
    opportunity = next(o for o in data["opportunities"]
                       if o["id"] == "demo-vision")
    assert opportunity["synthetic"] is True
    assert data["profile"]["academic_year"] >= opportunity["eligibility"]["minimum_academic_year"]
    assert any(e["type"] == "NEW_OPPORTUNITY" and e["opportunity_id"] == opportunity["id"]
               for e in data["events"])

def test_public_opportunity_eligibility_remains_unknown():
    opportunity = next(o for o in load_demo()["opportunities"]
                       if o["id"] == "langchain-hackathon")
    assert opportunity["eligibility"] is None
