"""Severity classification against the Superlinked exemplar index."""

from conftest import load_example


def test_login_outage_is_sev1(classifier):
    alert = load_example("alert_db_latency.json")  # noqa: F841 - sanity that examples load
    label, evidence = classifier.classify(
        "Login success rate collapsed right after the deploy; token validation "
        "errors everywhere and all users are being signed out."
    )
    assert label == "SEV1"
    assert evidence["top_exemplar_severity"] == "SEV1"


def test_stale_reads_are_sev3(classifier):
    label, _ = classifier.classify(
        "Customers see yesterday's stock levels; the read replica is a few "
        "minutes behind while writes succeed normally."
    )
    assert label == "SEV3"


def test_cache_pressure_is_sev2(classifier):
    alert = load_example("alert_cache_pressure.json")
    label, _ = classifier.classify(alert.text)
    assert label == "SEV2"
