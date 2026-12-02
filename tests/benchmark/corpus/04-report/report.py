import StringIO
import cStringIO


def render(rows):
    out = StringIO.StringIO()
    for key, value in rows.iteritems():
        if rows.has_key(key):
            out.write(unicode(key) + "=" + unicode(value) + "\n")
    return out.getvalue()


def quick(text):
    buf = cStringIO.StringIO()
    buf.write(text)
    return buf.getvalue()


print render({"a": 1, "b": 2}), long(5)
