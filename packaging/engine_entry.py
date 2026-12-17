"""Entry point of the frozen engine. The installer ships this as a sidecar next to the app."""

import multiprocessing

from engine.api.server import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # needed on Windows if anything ever spawns a worker
    main()
