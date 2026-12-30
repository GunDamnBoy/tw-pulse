"""CI 的告警與資料保存分開：來源延遲在最後時段告警，已回復的異常行情立即告警。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twpulse.health import alarm

if __name__ == '__main__':
    path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / 'site/data/internal/status.json'
    print(alarm(json.loads(path.read_text(encoding='utf-8')), sys.argv[1] if len(sys.argv) > 1 else ''))
