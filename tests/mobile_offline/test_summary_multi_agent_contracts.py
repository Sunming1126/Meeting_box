"""Contract/provenance tests only; no model-quality assertions or NPU requests."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'apps/meeting'))
from meeting_v2.summaries.multi_agent.guards import (
    ContractError, bind_evidence, content_hash, validate_ledger, validate_summary,
    canonical_actions, publication_gate)
from meeting_v2.summaries.multi_agent.evidence_store import assemble_ledger
from meeting_v2.summaries.multi_agent.orchestrator import MultiAgentPipeline


class MultiAgentContractsTest(unittest.TestCase):
    def setUp(self):
        self.values={name:json.loads((ROOT/'docs/summary-multi-agent/examples'/(name+'.json')).read_text(encoding='utf-8'))
                     for name in ['snapshot','facts','summary','verification']}
        self.source=self.values['snapshot'];self.facts=self.values['facts']
        self.summary=self.values['summary'];self.report=self.values['verification']

    def test_valid_evidence_and_canonical_action(self):
        validate_ledger(self.source,self.facts)
        action=canonical_actions(self.facts,self.summary)[0]
        self.assertEqual(action['owner'],'郑远')
        self.assertIsNone(action['dueRaw'])
        self.assertEqual(action['qualifiers'],['不能承诺完成时间'])
        self.assertEqual(publication_gate(self.source,self.facts,self.summary,self.report)['status'],'verified_draft')

    def test_fabricated_quote_rejected(self):
        self.facts['evidence'][0]['quote']='明天对外发布'
        with self.assertRaises(ContractError):validate_ledger(self.source,self.facts)

    def test_ambiguous_quote_needs_offset(self):
        source=dict(segmentId='S1',text='同意。同意。')
        with self.assertRaises(ContractError):bind_evidence(source,'同意','E1')
        self.assertEqual(bind_evidence(source,'同意','E1',char_start=3)['charEnd'],5)

    def test_unmentioned_owner_rejected(self):
        self.facts['facts'][1]['owner']='何静'
        with self.assertRaises(ContractError):validate_ledger(self.source,self.facts)

    def test_proposal_cannot_enter_decisions(self):
        self.facts['facts'][0].update(kind='proposal',state='proposed')
        self.summary['ledgerHash']=content_hash(self.facts)
        with self.assertRaises(ContractError):validate_summary(self.source,self.facts,self.summary)

    def test_title_does_not_hide_missing_action(self):
        self.summary['conclusion']['actions']=[]
        result=validate_summary(self.source,self.facts,self.summary)
        self.assertEqual(result['missingFactIds'],['F0002'])

    def test_every_source_segment_must_be_audited(self):
        self.report['audits']['sourceSegmentIds']=['S0001']
        result=publication_gate(self.source,self.facts,self.summary,self.report)
        self.assertFalse(result['auditComplete'])
        self.assertEqual(result['status'],'needs_review')

    def test_old_report_cannot_approve_new_draft(self):
        self.summary['decisions'][0]['text']='只做内部试点'
        with self.assertRaises(ContractError):publication_gate(self.source,self.facts,self.summary,self.report)

    def test_invalid_action_candidate_is_retained_but_not_approved(self):
        self.summary['conclusion']['actions'].append(dict(factId='F0001'))
        self.report['summaryHash']=content_hash(self.summary)
        result=publication_gate(self.source,self.facts,self.summary,self.report)
        self.assertEqual(result['status'],'needs_review')
        self.assertEqual(len(self.summary['conclusion']['actions']),2)
        self.assertEqual(result['programIssues'][0]['target'],'summarizer')

    def test_proposal_assembled_with_program_owned_ids(self):
        proposal={'facts':[dict(localId='model-local-7',kind='action',state='confirmed',text='继续调查总结模型优化',
                      owner='郑远',proposedBy=None,dueRaw=None,qualifiers=['不能承诺完成时间'],
                      evidence=[dict(segmentId='S0002',quote=self.source['segments'][1]['text'])])], 'relations':[]}
        ledger=assemble_ledger(self.source,proposal)
        self.assertEqual(ledger['facts'][0]['factId'],'F0001')
        self.assertEqual(ledger['facts'][0]['evidenceIds'],['E0001'])

    def test_summary_coverage_feedback_retries_summarizer_only(self):
        calls=[]
        def extractor(**kwargs):calls.append('extract');return deepcopy(self.facts)
        def summarizer(**kwargs):
            calls.append('summarize');value=deepcopy(self.summary)
            if kwargs['feedback'] is None:value['conclusion']['actions']=[]
            return value
        def verifier(**kwargs):
            calls.append('verify');value=deepcopy(self.report)
            value['summaryHash']=content_hash(kwargs['summary'])
            return value
        runner=MultiAgentPipeline(extractor,summarizer,verifier,lambda *_:None)
        result=runner.run(self.source)
        self.assertEqual(calls,['extract','summarize','verify','summarize','verify'])
        self.assertEqual(result['gate']['status'],'verified_draft')
        self.assertEqual(result['repairs'],1)

    def test_unresolved_issue_stops_after_bounded_repairs(self):
        def verifier(**kwargs):
            value=deepcopy(self.report)
            value['issues']=[dict(target='both',code='uncertain')]
            return value
        runner=MultiAgentPipeline(lambda **_:deepcopy(self.facts),lambda **_:deepcopy(self.summary),verifier,lambda *_:None)
        result=runner.run(self.source)
        self.assertEqual(result['gate']['status'],'needs_review')
        self.assertEqual(result['repairs'],2)


if __name__=='__main__':unittest.main()
