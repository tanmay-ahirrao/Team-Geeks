"""The ONLY place Track C touches existing v21 code. Unwired methods raise NotWired."""


class NotWired(Exception):
    pass


class Ports:
    def evidence(self, ctx) -> dict:
        """Keys (all optional): before_hash, after_hash (hex perceptual hashes), before_label, after_label,
        pin (lat, lon), after_location (lat, lon), confirmation ('CONFIRMED'|'DISPUTED'|'PENDING'). No text."""
        raise NotWired

    def flag_for_officer(self, ctx, reasons: list): raise NotWired
    def send_reminder(self, ctx): raise NotWired
    def reopen(self, ctx): raise NotWired


_ports = Ports()


def configure(ports: Ports) -> None:
    global _ports
    _ports = ports


def get() -> Ports:
    return _ports
