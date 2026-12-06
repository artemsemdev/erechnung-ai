"""Expose the packaged review socket on the operator's loopback interface."""

import argparse
import asyncio
from pathlib import Path


async def _copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while chunk := await reader.read(65_536):
        writer.write(chunk)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def serve(socket: Path, port: int) -> None:
    limit = asyncio.Semaphore(24)

    async def forward(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        outgoing: asyncio.StreamWriter | None = None
        try:
            async with asyncio.timeout(90), limit:
                incoming, outgoing = await asyncio.open_unix_connection(socket)
                async with asyncio.TaskGroup() as pipes:
                    pipes.create_task(_copy(reader, outgoing))
                    pipes.create_task(_copy(incoming, writer))
        except (OSError, TimeoutError, ExceptionGroup):
            pass
        finally:
            if outgoing is not None:
                outgoing.close()
            writer.close()

    server = await asyncio.start_server(forward, "127.0.0.1", port)
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    asyncio.run(serve(args.socket, args.port))


if __name__ == "__main__":
    main()
