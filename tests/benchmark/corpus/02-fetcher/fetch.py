import urllib2
import urlparse
import cookielib


def fetch(url):
    jar = cookielib.CookieJar()
    parts = urlparse.urlparse(url)
    try:
        body = urllib2.urlopen(url).read()
    except urllib2.URLError, exc:
        print "failed:", exc
        return None
    return parts.netloc, len(body)


if __name__ == "__main__":
    print fetch("http://example.invalid/")
