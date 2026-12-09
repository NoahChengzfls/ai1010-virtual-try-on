"""Continue a single-attempt interrupted run without repeating uncertain requests.

Run only after the interruption's cause has been resolved/authorized. Every reserved but
unrecorded request is marked unknown and never reissued. Inputs, prompts and settings must match.
"""
import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from evaluation.run_eval import RESULT_FIELDS, read_manifest
from vto.config import get_settings
from vto.pipeline import VARIANTS, run_tryon
from vto.prompts import PROMPTS
from vto.providers import make_image_provider


def resume(run: Path, provider=None):
    config = json.loads((run / 'run_config.json').read_text())
    status = json.loads((run / 'run_status.json').read_text())
    if status['state'] != 'interrupted_approval_review':
        raise ValueError('Only an explicitly interrupted run may be resumed')
    settings = get_settings()
    for key in ('backend', 'image_model', 'image_size', 'seed', 'max_attempts'):
        if getattr(settings, key) != config[key]:
            raise ValueError(f'Setting changed: {key}')
    if settings.max_attempts != 1 or settings.is_mock:
        raise ValueError('Resume supports single-attempt live runs only')
    manifest = Path(config['manifest'])
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != config['manifest_sha256']:
        raise ValueError('Manifest changed')
    pairs = read_manifest(manifest)
    for pair in pairs:
        for field in ('person_file', 'garment_file'):
            data = (manifest.parent / pair[field]).read_bytes()
            if hashlib.sha256(data).hexdigest() != config['input_sha256'][pair['pair_id']][field]:
                raise ValueError('Input bytes changed')
    for name, variant in config['variants'].items():
        if VARIANTS[name].__dict__ != variant or PROMPTS[variant['prompt_version']] != config['prompts'][variant['prompt_version']]:
            raise ValueError('Workflow or prompt changed')
    plan = [(pair, variant) for pair in pairs for variant in config['variants']]
    with (run / 'results.csv').open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    if [(r['pair_id'], r['variant']) for r in rows] != [(p['pair_id'], v) for p, v in plan[:len(rows)]]:
        raise ValueError('Recorded request order differs from the frozen plan')
    reserve = config['reserve_per_attempt_usd']
    reserved_count = round(status['budget_reserved_usd'] / reserve)
    if abs(reserved_count * reserve - status['budget_reserved_usd']) > 1e-8 or not len(rows) <= reserved_count <= len(plan):
        raise ValueError('Ambiguous reservation ledger')
    if len(plan) * reserve > config['max_cost_usd'] + 1e-8:
        raise ValueError('Remaining full plan exceeds original budget')
    for pair, variant in plan[len(rows):]:
        if list((run / 'outputs').glob(f"{pair['pair_id']}__{variant}.*")):
            raise ValueError('Unrecorded output exists; inspect before continuing')
    provider = provider or make_image_provider(settings)
    cost = sum(float(r['cost_usd'] or 0) for r in rows)
    completed = len(rows)
    reserved = status['budget_reserved_usd']
    unknown = reserved_count - len(rows)
    def save(state):
        status.update(state=state, recorded_requests=completed, budget_reserved_usd=round(reserved, 6),
                      successful_response_estimate_usd=round(cost, 6), unresolved_reserved_requests=unknown)
        (run / 'run_status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    with (run / 'results.csv').open('a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=RESULT_FIELDS)
        for pair, variant in plan[len(rows):reserved_count]:
            writer.writerow(dict(pair_id=pair['pair_id'], variant=variant,
                prompt_version=VARIANTS[variant].prompt_version, preprocess=VARIANTS[variant].preprocess,
                ok=False, error_kind='interrupted_unknown', error_detail='Reserved before interruption; outcome unknown; not reissued',
                attempts=1, cost_usd=0, backend=settings.backend, model=settings.image_model,
                budget_reserved_usd=reserve, finished_at=datetime.now(timezone.utc).isoformat()))
            completed += 1
        f.flush()
        save('resuming')
        for pair, variant in plan[reserved_count:]:
            reserved += reserve
            save('resuming')
            result = run_tryon((manifest.parent / pair['person_file']).read_bytes(),
                              (manifest.parent / pair['garment_file']).read_bytes(), variant, provider, settings)
            output = ''
            if result.ok:
                output = f"outputs/{pair['pair_id']}__{variant}." + ('png' if 'png' in result.mime else 'jpg')
                (run / output).write_bytes(result.image)
            record = result.record()
            writer.writerow({**{k: record.get(k, '') for k in RESULT_FIELDS}, 'pair_id': pair['pair_id'],
                             'output_file': output, 'budget_reserved_usd': reserve,
                             'finished_at': datetime.now(timezone.utc).isoformat()})
            f.flush()
            cost += result.cost_usd
            completed += 1
            save('resuming')
            print(f"[{completed}/{len(plan)}] {pair['pair_id']} {variant}: {'ok' if result.ok else result.error_kind}", flush=True)
    save('complete_with_unresolved_request' if unknown else 'complete')
    return run


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    resume(parser.parse_args().run)
