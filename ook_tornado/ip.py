import tornado.web
import socket
from . import util

class Handler(util.BaseHandler):
    def get(self):

        IP = "hello"
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # doesn't even have to be reachable
            s.connect(('10.255.255.255', 1))
            IP = s.getsockname()[0]
        except:
            IP = '127.0.0.1'
        finally:
            s.close()

        loc = "http://{}:8888".format(IP)

        self.render("ip.html", location=loc )
