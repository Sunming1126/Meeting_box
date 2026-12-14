"""Reference control flow; caller supplies agents, chunk planning and schema validation.

No HTTP adapter or production-worker registration is included in this prototype.
The three agents reuse one 2B model sequentially, with separate request contexts.
"""
from .guards import publication_gate, validate_ledger


class MultiAgentPipeline:
    def __init__(self, extractor, summarizer, verifier, validate_contract, max_repairs=2):
        if type(max_repairs) is not int or not 0 <= max_repairs <= 2:
            raise ValueError('max_repairs must be 0..2')
        self.extractor = extractor
        self.summarizer = summarizer
        self.verifier = verifier
        self.validate_contract = validate_contract
        self.max_repairs = max_repairs

    def run(self, snapshot):
        self.validate_contract('Snapshot', snapshot)
        ledger, summary, feedback = None, None, None
        for attempt in range(self.max_repairs+1):
            # Extractor owns fact corrections. Verifier cannot silently edit source/facts.
            if ledger is None or feedback['target'] in ('extractor', 'both'):
                ledger = self.extractor(snapshot=snapshot, previous=ledger, feedback=feedback)
                self.validate_contract('FactLedger', ledger)
                validate_ledger(snapshot, ledger)
            summary = self.summarizer(snapshot=snapshot, ledger=ledger, previous=summary, feedback=feedback)
            self.validate_contract('SummaryDraft', summary)
            # Must audit original source, not just the extracted ledger.
            report = self.verifier(snapshot=snapshot, ledger=ledger, summary=summary)
            self.validate_contract('VerificationReport', report)
            gate = publication_gate(snapshot, ledger, summary, report)
            if gate['status'] == 'verified_draft':
                return dict(snapshotId=snapshot['snapshotId'], sourceHash=snapshot['sourceHash'],
                            ledger=ledger, summary=summary, verification=report, gate=gate, repairs=attempt)
            targets = {i['target'] for i in gate['issues']}
            # Reference/coverage omissions in draft can be repaired by summarizer;
            # incomplete source audit must recheck extraction and verification.
            target = 'both' if not gate['auditComplete'] or 'both' in targets else ('extractor' if 'extractor' in targets else 'summarizer')
            feedback = dict(target=target, report=report, coverage=gate['coverage'],programIssues=gate.get('programIssues',[]))
        return dict(snapshotId=snapshot['snapshotId'], sourceHash=snapshot['sourceHash'],
                    ledger=ledger, summary=summary, verification=report, gate=gate, repairs=self.max_repairs)
