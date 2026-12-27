from dataclasses import dataclass, field


@dataclass
class State:
    """Shared state passed between agents. Every message is kept for the audit log."""

    config: dict
    prices: object = None
    returns: object = None
    weights: dict = None
    benchmark: object = None
    summary: dict = None
    assets: object = None
    scenarios: list = field(default_factory=list)
    profile: dict = None
    prices_full: object = None
    stress: list = field(default_factory=list)
    tail: dict = None
    clusters: dict = None
    ranges: list = field(default_factory=list)
    backtest: dict = None
    facts: dict = None
    narrative: str = ""
    issues: list = field(default_factory=list)
    log: list = field(default_factory=list)

    def say(self, agent: str, message: str, **extra):
        self.log.append({"agent": agent, "message": message, **extra})
