import pytest

from loopai.skills.ObtainerCLI.text2sql_pipeline.validation import evidence_issues


@pytest.mark.parametrize('evidence', [
    'Revenue in USD. transaction.RootBeerID = rootbeer.RootBeerID.',
    '`transaction.RootBeerID`=`rootbeer.RootBeerID`',
    'To compute averages, remove "US$" and commas, then convert to numeric values.',
])
def test_solution_steps_in_final_task_evidence_are_rejected(evidence):
    assert evidence_issues(evidence)


@pytest.mark.parametrize('evidence', [
    'Salary is stored as text with the US$ currency prefix and comma thousands separators.',
    'HighRisk = high risk. Revenue is measured in USD.',
    'The columns transaction.RootBeerID and rootbeer.RootBeerID identify root beer products.',
])
def test_legitimate_units_storage_formats_and_identifiers_remain_available(evidence):
    assert not evidence_issues(evidence)
