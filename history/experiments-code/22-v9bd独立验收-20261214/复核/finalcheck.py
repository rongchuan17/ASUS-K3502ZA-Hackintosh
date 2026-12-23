from pathlib import Path
import datetime,sys,json
o=Path(__file__).resolve().parents[1];e=o/'证据';root=o.parent/'07-增量诊断'
r=next(root.glob('20261214-v9bd-重启*'))
sys.path.insert(0,str(next(r.parent.glob('20261214-v9bd-WA*'))/'deploy'))
import verify_v9bd_post_reboot as v
v1=v.d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=v.d.EXPECTED_MODULE_UUID,candidate_root=v.V9BD_WORK)
v1.update(read_at=datetime.datetime.now().astimezone().isoformat(),ioreg=v.sample_ioreg_v9bd())
(e/'final.json').write_text(json.dumps(v1,indent=2)+'\n')
print(v1['read_at'],v1['install_status'],v1['runtime_status'],v1['runtime_details']['wake_epoch'],v1['runtime_details']['zero_counters'])
