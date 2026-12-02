import sys


def count(path):
    totals = {}
    try:
        handle = open(path)
    except IOError, err:
        print "cannot open", path, err
        return totals
    for line in handle.readlines():
        for word in line.split():
            if totals.has_key(word):
                totals[word] += 1
            else:
                totals[word] = 1
    return totals


if __name__ == "__main__":
    name = raw_input("file: ")
    for word, n in count(name).items():
        print "%s=%d" % (word, n)
    for i in xrange(3):
        print >>sys.stderr, "pass", i
