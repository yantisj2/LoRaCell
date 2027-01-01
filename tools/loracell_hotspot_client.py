# Copyright (c) 2027 Jonathan Yantis. MIT.
"""Optional BLE client transport for an already paired, connected GATT client.

The application supplies its protected admission exchange and verifies the
reply against its own network, identity and transaction. Never pass a PSK.
"""
import asyncio
from contextlib import asynccontextmanager

SERVICE='9a059dc3-674e-45fa-a1b8-f0ada6319e20'
FRAME='9a059dc3-674e-45fa-a1b8-f0ada6319e21'
STATUS='9a059dc3-674e-45fa-a1b8-f0ada6319e22'
JOIN,DATA,SAMPLE,RECEIPT=range(1,5)
CLOSED,AVAILABLE,JOINING,READY,BUSY=range(5)


class Link:
    def __init__(self,client):
        self.client=client
        self.active=False
        self.incoming=asyncio.Queue(maxsize=4)
        self.dropped=0

    def _receive(self,characteristic,value):
        if len(value)!=49 or value[0] not in (JOIN,DATA,RECEIPT):
            self.dropped+=1
            return
        try:
            self.incoming.put_nowait((value[0],bytes(value[1:])))
        except asyncio.QueueFull:
            self.dropped+=1

    async def status(self):
        value=await self.client.read_gatt_char(STATUS)
        if len(value)!=1 or value[0]>BUSY:
            raise ConnectionError('Invalid hotspot state')
        return value[0]

    async def send(self,kind,sealed):
        """Return on local acceptance. This is never an application receipt."""
        if not self.active:
            raise ConnectionError('Fresh admission required')
        if kind not in (DATA,SAMPLE,RECEIPT) or len(sealed)!=(24 if kind==SAMPLE else 48):
            raise ValueError('Invalid sealed record')
        state=await self.status()
        if state==BUSY:
            raise BlockingIOError('Retry after the next grant')
        if state!=READY:
            self.active=False
            raise ConnectionError('Hotspot lease ended')
        await self.client.write_gatt_char(FRAME,bytes([kind])+bytes(sealed),response=True)

    async def receive(self,timeout=60):
        """The application verifies and deduplicates before issuing any receipt."""
        if not self.active:
            raise ConnectionError('Fresh admission required')
        kind,body=await asyncio.wait_for(self.incoming.get(),timeout)
        if kind==JOIN or not self.active:
            self.active=False
            raise ConnectionError('Unexpected admission state')
        return kind,body


@asynccontextmanager
async def connect(client,proof,verify_grant,timeout=60):
    """Use a connected Bleak-compatible client. One session per BLE link."""
    if not callable(verify_grant) or len(proof)!=48 or not 0<timeout<=60:
        raise ValueError('Supply an admission proof and reply verifier')
    link=Link(client)
    if await link.status()!=AVAILABLE:
        raise PermissionError('Hotspot not accepting new clients')
    await client.start_notify(FRAME,link._receive)
    try:
        await client.write_gatt_char(FRAME,bytes([JOIN])+bytes(proof),response=True)
        kind,grant=await asyncio.wait_for(link.incoming.get(),timeout)
        if kind!=JOIN or verify_grant(grant) is not True or await link.status()!=READY:
            raise PermissionError('Network grant not verified')
        link.active=True
        yield link
    finally:
        link.active=False
        if client.is_connected:
            await client.stop_notify(FRAME)
