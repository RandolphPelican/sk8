"""Keep the server log readable: apps check in every few seconds and Fly checks
health every 15, so those requests are logged only when something goes wrong."""
import logging
import re

POLLED = re.compile(
    r"/api/v1/(health|matches/(active|open/list|queue/status|[0-9a-f-]{36}))(\?|$)")


class QuietPolling(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn logs: client address, method, path, HTTP version, status code
        if isinstance(record.args, tuple) and len(record.args) == 5:
            _, method, path, _, status = record.args
            if method == "GET" and status == 200 and POLLED.match(str(path)):
                return False
        return True


def quiet_polling() -> None:
    logging.getLogger("uvicorn.access").addFilter(QuietPolling())
