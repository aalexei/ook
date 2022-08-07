import tornado.ioloop
import tornado.web
from ook_core import ook, parsing
from . import util
import logging
import tempfile, os

        elif cmd == 'attach':
            uid = self.get_body_argument('uid')
            nextpage = self.get_body_argument('next')
            dnode = g.getuid(uid)
            if dnode is None:
                logging.error('UID %s does not exists in DB', uid)

            elif 'uploadfile' in self.request.files:
                uploadfile = self.request.files['uploadfile'][0]
                suffix = os.path.splitext(uploadfile.filename)[1]
                with tempfile.NamedTemporaryFile(suffix=suffix) as fp:
                    fp.write(uploadfile.body)

                    print(fp.name)
                    result = ook.addFile(g, fp.name)

                    if result['status'] == 'error':
                        raise Exception('got error on adding file: %s"'%result['error'])
                    elif result['status'] == 'exists':
                        raise Exception('The file is already in the database')
                    else:
                        fnode = result['node']
                        fnode['role'] = 'Suplemental'

                    result = ook.fileInspection(fnode)
                    ook.copyUserKeys(result['data'], fnode)
                    fnode.save()

                    order = 0
                    for e in dnode.outE('e.kind = "Attached"'):
                        order = max(order, e.get('order',0))

                    g.Edge(dnode,'Attached',fnode, order=order+1).save()

                    logging.info("Attached file")


            # does not change var_ variables
            self.redirect(nextpage)

