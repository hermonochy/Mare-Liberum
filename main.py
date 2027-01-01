import multiprocessing
import sys


if __name__ == "__main__":
    multiprocessing.freeze_support()
    from tidebound import Game
    Game().run(*sys.argv[1:2])
