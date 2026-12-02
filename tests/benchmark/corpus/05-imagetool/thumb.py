import numpy
from PIL import Image


def thumb(path):
    img = Image.open(path)
    img.thumbnail((64, 64))
    return numpy.asarray(img)


if __name__ == "__main__":
    print thumb("in.png").shape
