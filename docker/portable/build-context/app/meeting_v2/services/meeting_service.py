from ..repositories.meeting_store import MeetingStore
from ..summaries.worker import SummaryWorker
from ..models.distribution import ModelDistribution

class MeetingService:
    def __init__(self,root,*,llm=None,model_root=None,start_worker=True):
        self.store=MeetingStore(root);self.models=ModelDistribution(model_root)
        self.worker=SummaryWorker(self.store,llm) if start_worker else None
    def capabilities(self):return dict(boxId=self.store.box_id,protocolVersion=2,phone_transcript_v2=True,
                                       evidence_v1=True,models_download=True,box_asr=True)
    def close(self):
        if self.worker:self.worker.close()
