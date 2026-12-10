"""Communication channels (Phase C1).

Pedestal's coordination agents reach people where they are: voice calls
and SMS to customers, Slack to managers. OpsGraph models each channel
behind one interface with an outbox, so agent logic (confirm, collect
notes, reschedule, approve) is real while the transport is simulated —
the same honesty rule as the systems of record: the interface is the
contract a real Twilio/Slack connector slots into.
"""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class OutboxMessage:
    channel: str
    to: str
    body: str
    kind: str = "message"        # message | call | approval_request
    meta: dict = field(default_factory=dict)

class Outbox:
    def __init__(self):
        self.messages: list[OutboxMessage] = []
    def add(self, channel: str, to: str, body: str, kind: str = "message", meta: dict | None = None):
        msg = OutboxMessage(channel, to, body, kind, meta or {})
        self.messages.append(msg)
        return msg
    def by_channel(self, channel: str) -> list[OutboxMessage]:
        return [m for m in self.messages if m.channel == channel]

class VoiceChannel:
    name = "voice"
    def __init__(self, outbox: Outbox): self.outbox = outbox
    def call(self, to: str, script: str) -> OutboxMessage:
        return self.outbox.add("voice", to, script, kind="call")

class SMSChannel:
    name = "sms"
    def __init__(self, outbox: Outbox): self.outbox = outbox
    def send(self, to: str, body: str) -> OutboxMessage:
        return self.outbox.add("sms", to, body)

class SlackChannel:
    name = "slack"
    def __init__(self, outbox: Outbox): self.outbox = outbox
    def post(self, channel: str, body: str) -> OutboxMessage:
        return self.outbox.add("slack", channel, body)
    def request_approval(self, channel: str, body: str, queue_item_id: str) -> OutboxMessage:
        """An approval request posted to Slack; the human queue remains
        the system of record — Slack is the surface the manager sees."""
        return self.outbox.add("slack", channel, body, kind="approval_request",
                               meta={"queue_item_id": queue_item_id})

@dataclass
class ChannelSet:
    outbox: Outbox = field(default_factory=Outbox)
    def __post_init__(self):
        self.voice = VoiceChannel(self.outbox)
        self.sms = SMSChannel(self.outbox)
        self.slack = SlackChannel(self.outbox)
