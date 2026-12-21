import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import pro_history as h


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.sources = h.inputs()
        self.row = ['2026-27','KB손해보험','9','나웅진','OP','','KVL-P-001659','',
                    h.PREFIX+'155580',h.PREFIX+'162049','']
        self.rows['M'] = [r for r in self.rows['M'] if r[6]!=self.row[6]]+[self.row]
        self.source = next(n for n in self.sources if n['id'] == 162049)

    def test_repeat_and_removed(self):
        old = json.loads(h.FILE.read_text())
        saved, _ = h.build(self.rows, self.sources, old)
        self.assertEqual(h.build(self.rows, self.sources, saved)[0], saved)
        self.rows['M'].remove(self.row)
        self.assertEqual(h.build(self.rows, self.sources, saved)[0], saved)
        self.assertTrue(all(set(e)=={'event_id','player_id','event_type','team','notice_date','note','source_ids'}
                            for e in saved))

    def test_replay_real_notice(self):
        event = h.fact(self.row,self.source,True)
        self.assertEqual(event['note'],'포지션 변경 · OH → OP')
        self.assertEqual(event['notice_date'],'2026-12-21')
        self.source['events'][0]['confidence']='review'
        self.assertIsNone(h.fact(self.row,self.source,True))

    def test_conflict(self):
        self.rows['M'].append(self.row)
        events, held = h.build(self.rows,self.sources,[])
        self.assertGreaterEqual(held,2)
        self.assertFalse(any(e['player_id']==self.row[6] for e in events))

    def test_wrong_team_or_source(self):
        self.row[1]='한국전력'
        self.assertIsNone(h.fact(self.row,self.source,True))
        self.row[1]='KB손해보험'
        self.source['events'][0]['source_url']='https://example.org/'
        self.assertIsNone(h.fact(self.row,self.source,True))

    def test_change_needs_review(self):
        event=h.fact(self.row,self.source,True)
        event['note']='changed'
        with self.assertRaises(ValueError):
            h.build(self.rows,self.sources,[event])

    def test_pending_survives_second_collection(self):
        with tempfile.TemporaryDirectory() as temp:
            approved=Path(temp)/'baseline.json'
            approved.write_text('[]')
            queue=Path(temp)/'queue.json'
            from copy import deepcopy
            earlier = deepcopy(self.rows)
            with patch.object(h,'FILE',approved), patch.object(h,'revisions',return_value=['past']), \
                    patch.object(h,'inputs',side_effect=lambda rev=None: (earlier if rev else self.rows,self.sources)):
                h.record(queue)
                first=queue.read_bytes()
                queue.unlink()  # Cache eviction cannot erase an older roster event.
                self.rows['M'].remove(self.row)
                h.record(queue)
                self.assertEqual(first,queue.read_bytes())
                self.assertEqual(approved.read_text(),'[]')
                approved.write_bytes(first)
                h.record(queue)
                self.assertEqual(json.loads(queue.read_text()),[])
