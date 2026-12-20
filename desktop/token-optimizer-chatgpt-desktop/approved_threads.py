"""Per-launch, explicit thread selection for the isolated desktop preview."""
import install
import metrics
from watch_quality import BoundWatch


class ApprovedWatch(BoundWatch):
    """One exact ID per job, independent of the single-chat export and anchor."""
    def __init__(self, root, sid):
        install.validate_root(root, False)
        super().__init__(root, sid)
        self.started = None
        self.minimum_total = 0

    def rollout(self):
        return metrics._startup_rollout(self.home, self.sid, selected=True)

    def score(self):
        sample = metrics.bound_quality(metrics.Reader(self.home, quality=True), self.sid,
                                       self.path, self.version, expected_start=self.started,
                                       minimum_total=self.minimum_total)
        if sample:
            self.started = sample["startedAtMs"]
            self.minimum_total = sample["totalTokens"]
        return sample
