import signal
import sys

from config import load_dotenv

load_dotenv()

from engine import WorkerEngine  # noqa: E402
from http_api import run_server  # noqa: E402


def main():
    engine = WorkerEngine()

    def _handle_stop(signum, frame):
        engine.log("INFO", f"종료 신호({signum}) 수신")
        engine.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    engine.start()
    run_server(engine)


if __name__ == "__main__":
    main()
