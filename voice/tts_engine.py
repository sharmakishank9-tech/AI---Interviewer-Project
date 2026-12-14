"""Kokoro 0.4.7 compatibility for v1.1 release exports on Python 3.14."""


class SpeedTypeSession:
    """The pinned wrapper emits int32 speed for input_ids exports expecting float."""
    def __init__(self, session):
        self.session = session
        self.float_speed = any(i.name == "speed" and i.type == "tensor(float)" for i in session.get_inputs())

    def get_inputs(self):
        return self.session.get_inputs()

    def run(self, names, inputs):
        if self.float_speed:
            import numpy as np
            inputs = {**inputs, "speed": np.asarray(inputs["speed"], dtype=np.float32)}
        return self.session.run(names, inputs)


def load_engine(models):
    from kokoro_onnx import Kokoro
    engine = Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin"))
    engine.sess = SpeedTypeSession(engine.sess)
    return engine
