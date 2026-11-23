from types import SimpleNamespace

from data_platform.governance.zero_semantics import (
    ASK_BHALO_IMPUTED,
    PUBLISHER_IMPUTED_ZERO,
    REPORTED_VALUE,
    UNKNOWN_ZERO_ORIGIN,
    classify_published_zero,
    preserve_numeric,
    zero_claim_is_reported,
)
from data_platform.master_data.identity import KIND_ELECTRICITY_DISTRIBUTOR, normalize_org_name, organization_canonical_id
from data_platform.master_data.resolution import AMBIGUOUS, MATCHED, UNMATCHED, classify_org_match


def test_canonical_id_strategy():
    cid = organization_canonical_id(KIND_ELECTRICITY_DISTRIBUTOR, "Toronto Hydro-Electric System Limited")
    assert cid.startswith("bhalo:org:on:electricity-distributor:")
    assert "toronto-hydro" in cid


def test_exact_and_alias_and_ambiguous_and_unmatched():
    alectra = SimpleNamespace(id="alectra")
    elexicon = SimpleNamespace(id="elexicon")
    status, _, suggested, evidence = classify_org_match([alectra], [])
    assert status == MATCHED
    assert suggested == "alectra"
    assert evidence == "exact_name"
    status, _, suggested, evidence = classify_org_match([], [alectra])
    assert status == MATCHED
    assert evidence == "known_alias"
    status, _, suggested, evidence = classify_org_match([alectra], [elexicon])
    assert status == AMBIGUOUS
    assert suggested is None
    status, _, suggested, evidence = classify_org_match([], [])
    assert status == UNMATCHED


def test_historical_alias_normalization():
    assert normalize_org_name("PowerStream Inc.") == normalize_org_name("PowerStream Incorporated")
    assert normalize_org_name("Toronto Hydro-Electric System Limited") != normalize_org_name("Alectra Utilities Corporation")


def test_duplicate_canonical_utility_prevention():
    first = organization_canonical_id(KIND_ELECTRICITY_DISTRIBUTOR, "Alectra Utilities Corporation")
    second = organization_canonical_id(KIND_ELECTRICITY_DISTRIBUTOR, "Alectra Utilities Corporation")
    assert first == second


def test_zero_semantics_do_not_invent_null_or_reported_status():
    assert preserve_numeric(0, publisher_blank_to_zero=True) == 0
    assert preserve_numeric(0, publisher_blank_to_zero=False) == 0
    assert preserve_numeric(None) is None
    status = classify_published_zero(publisher_blank_to_zero=True)
    assert status == UNKNOWN_ZERO_ORIGIN
    assert status != REPORTED_VALUE
    assert status != PUBLISHER_IMPUTED_ZERO
    assert zero_claim_is_reported(status) is False
    assert classify_published_zero(publisher_blank_to_zero=False) == REPORTED_VALUE
    assert classify_published_zero(publisher_blank_to_zero=True, ask_bhalo_imputed=True) == ASK_BHALO_IMPUTED
