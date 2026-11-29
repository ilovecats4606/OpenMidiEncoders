"""Dev helper: send API messages to a running OpenMidiEncoders and print what comes back.
usage: python dev/api_try.py '<json message>' ['<json message>' ...]   (a number = wait that many seconds)"""
import asyncio
import json
import sys

import aiohttp


async def main(args):
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:47800/ws") as ws:
            await ws.send_json({"type": "hello", "name": "api_try"})
            for a in args:
                try:
                    await asyncio.sleep(float(a))
                    continue
                except ValueError:
                    await ws.send_json(json.loads(a))
            end = asyncio.get_event_loop().time() + 0.6
            while (left := end - asyncio.get_event_loop().time()) > 0:
                try:
                    msg = await ws.receive(timeout=left)
                except asyncio.TimeoutError:
                    break
                if msg.type == aiohttp.WSMsgType.TEXT:
                    print(msg.data[:400])


asyncio.run(main(sys.argv[1:]))
