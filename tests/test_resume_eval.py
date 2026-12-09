import csv
import json
from pathlib import Path

import pytest

from evaluation import run_eval, resume_eval
from vto.providers.base import ImageResponse


def interrupted(tmp_path, monkeypatch, person_bytes, garment_bytes):
    monkeypatch.setenv('VTO_BACKEND', 'vertex')
    monkeypatch.setenv('VTO_MAX_ATTEMPTS', '1')
    (tmp_path/'person.jpg').write_bytes(person_bytes)
    (tmp_path/'garment.png').write_bytes(garment_bytes)
    manifest = tmp_path/'manifest.csv'
    manifest.write_text('pair_id,person_file,garment_file\nT1,person.jpg,garment.png\nT2,person.jpg,garment.png\n')
    class Interrupt:
        name = 'vertex'
        model = 'test'
        calls = 0
        def generate(self, request):
            self.calls += 1
            if self.calls == 2:
                raise KeyboardInterrupt()
            return ImageResponse(image=garment_bytes, mime='image/png', model='test')
    with pytest.raises(KeyboardInterrupt):
        run_eval.main(['--manifest',str(manifest),'--out',str(tmp_path/'runs'),'--max-cost','0.8'], provider=Interrupt())
    run = next((tmp_path/'runs').iterdir())
    p=run/'run_status.json'; status=json.loads(p.read_text()); status['state']='interrupted_approval_review';p.write_text(json.dumps(status))
    return run


def test_resume_never_reissues_uncertain_request(tmp_path, monkeypatch, person_bytes, garment_bytes):
    run=interrupted(tmp_path,monkeypatch,person_bytes,garment_bytes)
    class Remaining:
        name = 'vertex'
        model = 'test'
        calls=0
        def generate(self, request):
            self.calls+=1
            return ImageResponse(image=garment_bytes,mime='image/png',model='test')
    provider=Remaining(); resume_eval.resume(run,provider)
    rows=list(csv.DictReader((run/'results.csv').open()))
    assert provider.calls == 2
    assert len(rows)==4 and rows[1]['error_kind']=='interrupted_unknown'
    assert rows[1]['output_file']=='' and rows[1]['latency_s']==''
    status=json.loads((run/'run_status.json').read_text())
    assert status['budget_reserved_usd']==pytest.approx(0.8)
    assert status['unresolved_reserved_requests']==1
    assert status['state']=='complete_with_unresolved_request'
    with pytest.raises(ValueError,match='explicitly interrupted'):
        resume_eval.resume(run,provider)


def test_changed_input_blocks_resume_before_call(tmp_path, monkeypatch, person_bytes, garment_bytes):
    run=interrupted(tmp_path,monkeypatch,person_bytes,garment_bytes)
    (tmp_path/'person.jpg').write_bytes(b'changed')
    with pytest.raises(ValueError,match='Input bytes changed'):
        resume_eval.resume(run,object())
