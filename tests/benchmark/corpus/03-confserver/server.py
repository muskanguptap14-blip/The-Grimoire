import ConfigParser
import SocketServer
import BaseHTTPServer
import Queue

cfg = ConfigParser.SafeConfigParser()
cfg.read("server.ini")
jobs = Queue.Queue()


class Handler(BaseHTTPServer.BaseHTTPRequestHandler):
    def do_GET(self):
        jobs.put(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write("queued %d" % jobs.qsize())


if __name__ == "__main__":
    port = int(cfg.get("server", "port"))
    print "serving on", port
    BaseHTTPServer.HTTPServer(("", port), Handler).serve_forever()
