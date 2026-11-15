"""Recipe selection and pinned snapshots must respect evaluation protection."""
import pytest

from loopai.agents.Obtainer.datamixer import contam, recipe, snapshot
from loopai.agents.Obtainer.datamixer.store import DataStore


def add(store, name, **metadata):
    dataset_id = store.catalog.add_dataset(name)
    store.ingest_records(dataset_id, [dict(content=dict(instruction=name, input='', output='answer'))],
        defaults=dict(quality_level='L4', stage='sft', **metadata), decontaminate=False)
    return dataset_id


@pytest.fixture
def lake(tmp_path):
    store = DataStore.init(tmp_path / 'lake')
    yield store
    store.close()


def test_plan_preview_selection_and_export_exclude_protected_rows(lake):
    clean = add(lake, 'clean')
    add(lake, 'contaminated', is_contaminated=1)
    add(lake, 'guard', guard_only=True)
    evaluation = add(lake, 'evaluation')
    lake.catalog.conn.execute("UPDATE samples SET stage='eval' WHERE dataset_id=?", (evaluation,))
    benchmark = add(lake, 'benchmark')
    contam.register(lake.root, 'guard', ['a reference question'],
        benchmark_dataset=dict(id=benchmark, name='benchmark'))
    lake.catalog.commit()
    config = recipe.parse_recipe(dict(stage='sft', total_samples=1, apply_stage_filter=False,
        buckets=[dict(name='all', weight=1, quality_tiers=[dict(min=0, weight=1)])]))
    lake.catalog.conn.execute('UPDATE samples SET quality_score=1')
    lake.catalog.commit()
    planned = recipe.plan(lake, config)
    assert planned['buckets'][0]['available_samples'] == 1
    assert planned['buckets'][0]['tiers'][0]['available_samples'] == 1
    preview = recipe.preview(lake, config, per_bucket=20)
    clean_id = lake.catalog.query(dataset_id=clean)[0]['sample_id']
    assert [row['sample_id'] for row in preview['samples']['all']] == [clean_id]
    selected, _ = recipe.select(lake, config)
    assert [row.sample_id for row in selected] == [clean_id]
    exported = recipe.export(lake, config, snapshot=True)
    pinned = snapshot.get(lake, exported['snapshot_id'])
    assert [row['sample_id'] for row in pinned['members']] == [clean_id]
    assert recipe.export(lake, config, from_snapshot=pinned['id'])['selected_samples'] == 1


@pytest.mark.parametrize('case', ['contaminated', 'guard', 'eval', 'benchmark', 'l3'])
def test_snapshot_cannot_bypass_current_quality_or_protection(lake, case):
    dataset_id = add(lake, 'originally-safe')
    pinned = snapshot.create(lake, dataset=dataset_id)
    if case == 'benchmark':
        contam.register(lake.root, 'guard', ['reference'],
            benchmark_dataset=dict(id=dataset_id, name='originally-safe'))
    elif case == 'guard':
        lake.catalog.conn.execute("UPDATE samples SET tags_json='{\"guard_only\":true}'")
    else:
        field, value = {'contaminated': ('is_contaminated', 1),
                        'eval': ('stage', 'eval'), 'l3': ('quality_level', 'L3')}[case]
        lake.catalog.conn.execute(f'UPDATE samples SET {field}=?', (value,))
    lake.catalog.commit()
    config = recipe.parse_recipe(dict(stage='sft', total_samples=1, buckets=[dict(name='all', weight=1)]))
    with pytest.raises(recipe.ExportQualityError) as error:
        recipe.export(lake, config, from_snapshot=pinned['id'])
    assert error.value.diagnostic['code'] == ('sft_requires_l4' if case == 'l3' else 'protected_training_data')


def test_snapshot_cannot_bypass_recipe_target(lake):
    dataset_id = add(lake, 'small-result')
    pinned = snapshot.create(lake, dataset=dataset_id)
    config = recipe.parse_recipe(dict(stage='sft', total_samples=2, buckets=[dict(name='all', weight=1)]))
    with pytest.raises(recipe.ExportQualityError) as error:
        recipe.export(lake, config, from_snapshot=pinned['id'])
    assert error.value.diagnostic['code'] == 'recipe_target_unmet'
