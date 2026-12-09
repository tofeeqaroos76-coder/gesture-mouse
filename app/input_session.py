"""Frame-delivery safety boundary for the virtual preview; no OS operations."""
import math


class InputSession:
    def __init__(self, engine):
        self.engine = engine
        self.paused = False
        self.cutoff = float('-inf')
        self.last_sample = float('-inf')
        self.last_delivery = None

    def toggle(self, now):
        self.paused = not self.paused
        self.cutoff = now
        self.last_delivery = None
        return self.engine.cancel('模拟追踪中断／暂停；先分开两指后恢复')

    def update(self, captured_at, observation, now):
        if self.paused or captured_at <= self.cutoff or captured_at <= self.last_sample:
            return []
        if not math.isfinite(captured_at) or not math.isfinite(now):
            return self.engine.cancel('时间无效，已取消')
        if not 0 <= now-captured_at <= .25:
            return self.engine.cancel('过期画面：已取消')
        self.last_sample = captured_at
        self.last_delivery = now
        return self.engine.update(captured_at, observation)

    def tick(self, now):
        if not self.paused and self.last_delivery is not None and now-self.last_delivery > .3 and self.engine.pressed:
            return self.engine.cancel('画面停顿：已释放')
        return []
