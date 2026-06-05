import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from game import App


def main():
    app = App()
    app.run()


if __name__ == "__main__":
    main()
