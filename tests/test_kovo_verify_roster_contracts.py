import importlib.util
from copy import deepcopy
import pathlib
import unittest

TARGET=pathlib.Path(__file__).resolve().parents[1]/"scripts"/"kovo_verify_roster_contracts.py"
spec=importlib.util.spec_from_file_location("kovo_verify_roster_contracts",TARGET)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def notice(nid,gender,team,title,people=None,events=None,date="2026-06-30"):
    return {"id":nid,"gender":gender,"team":team,"title":title,"source_url":f"https://kovo.co.kr/news/official-notices/{nid}","published_at":date,
            "players":people or [],"events":events or []}

def event(nid,name,kind,gender="남",team="OK저축은행",**extra):
    item={"event_id":str(nid)+"-01","source_url":f"https://kovo.co.kr/news/official-notices/{nid}",
          "notice_date":"2026-09-01","effective_date":"2026-09-01","season":"2026-27",
          "gender":gender,"kind":kind,"player_name":name,"confidence":"high"}
    item.update(extra)
    return item

class TestProjection(unittest.TestCase):
    def test_quota_registration_termination_is_inactive(self):
        original=notice(10,"남","KB손해보험","2026-2027시즌 KB손해보험 선수등록(1차) 공시",
            people=[{"player_name":"타루샤 차메스","number":"5","position":"아웃사이드히터"}])
        change=event(158328,"타루샤 차메스","registration_termination",team="KB손해보험")
        result=module.project([original,notice(158328,"남","KB손해보험","아시아쿼터 선수 등록 해지",events=[change])])
        self.assertEqual(result["active_players"],[])
        self.assertEqual(result["audit"]["applied_events"],1)

    def base(self):
        return notice(10,"남","OK저축은행","2026-2027시즌 OK저축은행 선수등록(1차) 공시",
          people=[{"player_name":"김테스트","number":"10","position":"세터","salary_krw":50000000,"option_krw":10000000,"total_krw":60000000}])

    def test_new_and_release(self):
        docs=[self.base(),notice(11,"남","OK저축은행","추가선수 등록",events=[
            event(11,"박테스트","registration",to_team="OK저축은행",jersey_number="2",salary_krw=20000000,option_krw=5000000)]),
            notice(12,"남","OK저축은행","자유신분",events=[event(12,"김테스트","free_agent")])]
        result=module.project(docs)
        self.assertEqual(result["audit"]["total"],1)
        self.assertEqual(result["active_players"][0]["name"],"박테스트")
        self.assertEqual(result["active_players"][0]["total_krw"],25000000)

    def test_transfer_removes_from_source(self):
        first=self.base()
        ev=event(15,"김테스트","transfer",from_team="OK저축은행",to_team="삼성화재",salary_krw=45000000,option_krw=5000000)
        result=module.project([first,notice(15,"남","삼성화재","이적선수",events=[ev])])
        self.assertEqual(result["audit"]["total"],1)
        self.assertEqual(result["active_players"][0]["team"],"삼성화재")
        self.assertEqual(result["active_players"][0]["salary_krw"],45000000)

    def test_change_and_reject_low_confidence(self):
        first=self.base()
        a=event(11,"김테스트","number_change",new_number="5")
        b=event(12,"김테스트","position_change",confidence="review",new_position="리베로")
        result=module.project([first,notice(11,"남","OK저축은행","배번 변경",events=[a]),
                                     notice(12,"남","OK저축은행","포지션 변경",events=[b])])
        self.assertEqual(result["active_players"][0]["number"],"5")
        self.assertEqual(result["active_players"][0]["position"],"세터")
        self.assertEqual(len(result["audit"]["blocked_events"]),1)

    def test_old_season_not_reapplied(self):
        old=event(20,"김테스트","free_agent",season="2025-26")
        result=module.project([self.base(),notice(20,"남","OK저축은행","2025-26 자유신분",events=[old])])
        self.assertEqual(result["audit"]["total"],1)
        self.assertEqual(result["audit"]["prior_season_events_ignored"],1)

    def test_loan_expiry_based_on_current_date(self):
        ev=event(18,"김테스트","loan",destination="대만 구단",loan_start="2026-07-01",loan_end="2026-09-30")
        n=notice(18,"남","OK저축은행","해외임대선수",events=[ev])
        during=module.project([self.base(),n],as_of="2026-08-01")
        after=module.project([self.base(),n],as_of="2026-10-15")
        self.assertEqual(during["audit"]["total"],0)
        self.assertEqual(after["audit"]["total"],0)
        self.assertEqual(after["audit"]["warnings"][0]["reason"],"loan_expired_unverified_return")

        restored=event(19,"김테스트","registration",to_team="OK저축은행")
        confirmed=module.project([self.base(),n,notice(19,"남","OK저축은행","재등록",events=[restored])],as_of="2026-10-15")
        self.assertEqual(confirmed["audit"]["total"],1)

    def test_identical_names_different_clubs_not_merged(self):
        docs=[self.base(),notice(11,"남","삼성화재","2026-2027시즌 삼성화재 선수등록(1차) 공시",
             people=[{"player_name":"김테스트","number":"3","position":"OH"}])]
        result=module.project(docs)
        self.assertEqual(result["audit"]["total"],2)
        self.assertEqual(len(result["audit"]["same_name_multi_team"]),1)


class TestTrainingRegistration(unittest.TestCase):
    def notices(self):
        # Minimal factual fields from official notices; no HTML/PDF or MASTER copy.
        docs=[]
        for nid, name, date, category in (
                (158805,"이한샘 (수련선수)","2026-11-06","신인선수 등록"),
                (160269,"이한샘","2026-11-26","추가선수 등록")):
            ev=event(nid,name,"registration",to_team="KB손해보험",notice_id=nid,
                     jersey_number="22",position="세터",notice_date=date,effective_date=date)
            doc=notice(nid,"남","KB손해보험",f"2026-2027시즌 KB손해보험 {category}",events=[ev],date=date)
            doc["kind"]="registration"
            docs.append(doc)
        return docs

    def project(self, docs):
        return module.project(docs,as_of="2026-11-29")

    def test_official_training_annotation_is_one_registration_with_both_sources(self):
        docs=self.notices(); before=deepcopy(docs)
        result=self.project(docs)
        self.assertEqual(docs,before)
        self.assertEqual(result["audit"]["applied_events"],2)
        self.assertEqual(len(result["active_players"]),1)
        row=result["active_players"][0]
        self.assertEqual((row["name"],row["number"],row["position"]),("이한샘","22","세터"))
        self.assertEqual(row["registration_source"],docs[0]["source_url"])
        self.assertEqual(row["last_change_source"],docs[1]["source_url"])
        self.assertEqual(row["latest_change_date"],"2026-11-26")
        self.assertEqual(result["audit"]["training_registration_updates"][0]["previous_name"],"이한샘 (수련선수)")
        self.assertEqual(self.project(list(reversed(docs))),result)

    def test_different_number_position_name_team_or_gender_never_normalizes(self):
        for field,value in (("jersey_number","23"),("position","리베로"),("player_name","다른선수"),
                            ("to_team","우리카드"),("gender","여")):
            with self.subTest(field=field):
                docs=self.notices(); docs[1]["events"][0][field]=value
                result=self.project(docs)
                self.assertEqual(result["audit"]["training_registration_updates"],[])
                self.assertEqual(len(result["active_players"]),2)

    def test_only_exact_supported_annotation_and_categories(self):
        for old_name,old_title,new_title in (
                ("이한샘 (수련)",None,None),
                ("이한샘 (외국인)",None,None),
                ("이한샘",None,None),
                (None,"2026-2027시즌 KB손해보험 추가선수 등록",None),
                (None,None,"2026-2027시즌 KB손해보험 이적선수 등록"),
                (None,None,"2025-2026시즌 KB손해보험 추가선수 등록")):
            with self.subTest(old_name=old_name,old_title=old_title,new_title=new_title):
                docs=self.notices()
                if old_name: docs[0]["events"][0]["player_name"]=old_name
                if old_title: docs[0]["title"]=old_title
                if new_title: docs[1]["title"]=new_title
                self.assertEqual(self.project(docs)["audit"]["training_registration_updates"],[])

    def test_missing_or_untrusted_source_and_evidence_do_not_merge(self):
        for index,where,field,value in (
                (0,"notice","source_url","https://example.com/158805"),
                (1,"event","source_url","https://example.com/160269"),
                (0,"event","notice_id",1),(1,"event","notice_id",1),
                (0,"notice","kind","transfer"),(1,"notice","kind","transfer"),
                (0,"event","position",""),(1,"event","position",""),
                (1,"event","position","   "),
                (0,"event","jersey_number",""),(1,"event","jersey_number",""),
                (1,"event","confidence","review"),(1,"event","season","2025-26")):
            with self.subTest(index=index,where=where,field=field):
                docs=self.notices(); target=docs[index] if where=="notice" else docs[index]["events"][0]
                target[field]=value
                self.assertEqual(self.project(docs)["audit"]["training_registration_updates"],[])

    def test_nonchronological_future_or_invalid_dates_do_not_merge(self):
        for date in ("2026-11-05","2026-11-06","2026-12-01","not-a-date",""):
            with self.subTest(date=date):
                docs=self.notices()
                docs[1]["events"][0].update(effective_date=date,notice_date=date)
                self.assertEqual(self.project(docs)["audit"]["training_registration_updates"],[])
        docs=self.notices(); docs[1]["published_at"]="2026-11-27"
        self.assertEqual(self.project(docs)["audit"]["training_registration_updates"],[])

    def test_identity_conflict_dob_or_player_id_does_not_merge(self):
        for a,b in (("dob","birth_date"),("playerId","player_id"),("kovoPlayerId","kovo_player_id")):
            with self.subTest(field=a):
                docs=self.notices()
                docs[0]["events"][0][a]="2000-01-01" if a=="dob" else "P1"
                docs[1]["events"][0][b]="2001-01-01" if a=="dob" else "P2"
                result=self.project(docs)
                self.assertEqual(result["audit"]["training_registration_updates"],[])
                self.assertEqual(len(result["active_players"]),2)

    def test_duplicate_source_or_original_event_does_not_merge(self):
        docs=self.notices(); docs[0]["events"].append(deepcopy(docs[0]["events"][0]))
        self.assertEqual(self.project(docs)["audit"]["training_registration_updates"],[])
        docs=self.notices(); docs.append(deepcopy(docs[0]))
        self.assertEqual(self.project(docs)["audit"]["training_registration_updates"],[])

    def test_current_notice_multiple_same_name_dob_candidates_do_not_merge(self):
        docs=self.notices()
        first=docs[1]["events"][0]
        first["dob"]="2000-01-01"
        other=deepcopy(first); other.update(event_id="160269-02",dob="2001-01-01")
        docs[1]["events"].append(other)
        result=self.project(docs)
        self.assertEqual(result["audit"]["training_registration_updates"],[])
        self.assertEqual(len(result["active_players"]),2)

    def test_prior_notice_spacing_variant_dob_candidates_do_not_merge(self):
        docs=self.notices()
        first=docs[0]["events"][0]
        first["dob"]="2000-01-01"
        other=deepcopy(first)
        other.update(event_id="158805-02",player_name="이한샘(수련선수)",dob="2001-01-01")
        docs[0]["events"].append(other)
        result=self.project(docs)
        self.assertEqual(result["audit"]["training_registration_updates"],[])
        self.assertEqual(len(result["active_players"]),2)

    def test_same_ids_in_distinct_namespaces_are_not_false_conflicts(self):
        docs=self.notices()
        for doc in docs:
            doc["events"][0].update(playerId="KVL-P-EXAMPLE",kovoPlayerId="12345")
        self.assertEqual(len(self.project(docs)["audit"]["training_registration_updates"]),1)

    def test_ambiguous_same_name_or_occupied_number_stays_blocked(self):
        for name,number in (("이한샘","23"),("다른선수","22")):
            with self.subTest(name=name):
                docs=self.notices()
                ev=event(159000,name,"registration",to_team="KB손해보험",jersey_number=number)
                docs.append(notice(159000,"남","KB손해보험","추가선수 등록",events=[ev]))
                result=self.project(docs)
                self.assertEqual(result["audit"]["training_registration_updates"],[])
                self.assertGreaterEqual(len(result["active_players"]),2)



class ReviewedNotices(unittest.TestCase):
    def test_original_events_and_review_boundary(self):
        import json
        data = TARGET.parents[1] / 'data/kovo/official-notices/2026-27/index.json'
        notices = json.loads(data.read_text(encoding='utf-8'))['notices']
        docs = [n for n in notices if n['id'] in (155577,157686,158242)]
        original = deepcopy(docs)
        result = module.project(docs, as_of='2026-10-28')
        self.assertEqual(docs, original)
        kal = {x['name']: x for x in result['active_players'] if x['team']=='대한항공'}
        self.assertEqual(kal['이준']['number'],'13')
        self.assertIsNone(kal['이준']['salary_krw'])
        self.assertIsNone(kal['이준']['option_krw'])
        self.assertEqual(kal['김영태']['position'],'미들블로커')
        self.assertTrue(kal['김영태']['last_change_source'].endswith('/157686'))
        for key in ('html_sha256','team','source_url'):
            altered=deepcopy(docs)
            for n in altered:
                if n['id'] != 155577:
                    n[key]='different'
            rejected = module.project(altered,as_of='2026-10-28')['audit']['blocked_events']
            self.assertEqual({x['notice_id'] for x in rejected},{158242,157686})


if __name__=="__main__":
    unittest.main()
