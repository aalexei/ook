import tornado.ioloop
import tornado.web
from ook_core import ook, parsing
from . import util
import logging
import tempfile, os

def formatError(error):
    out = []
    for k,v in error.items():
        out.append('<div>{}</div>'.format(k+': '+'; '.join(v)))

    return ' '.join(out)

class CommandHandler(util.BaseHandler):

    def post(self):
        cmd = self.get_body_argument('cmd')
        g=self.settings['g']

        # if cmd == 'groups':
        #     uids = self.get_body_argument('uids')
        #     groupchanges = self.get_body_arguments('groupchanges')
        #     nextpage = self.get_body_argument('next')

        #     util.runcommands(g, uids.split(","), groupchanges)
        #     self.redirect(nextpage)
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

        # elif cmd == 'rate':
        #     uid = self.get_body_argument('uid')
        #     rating = int(self.get_body_argument('rating'))
        #     nextpage = self.get_body_argument('next')
        #     dnode = g.getuid(uid)

        #     if rating == 0 and 'rating' in dnode:
        #         del dnode['rating']
        #     else:
        #         dnode['rating'] = rating
        #     dnode.save()

        #     # does not change var_ variables
        #     self.redirect(nextpage)

class Handler(util.BaseHandler):
    def get(self, uid):
        self.post(uid)

    def post(self, uid):

        g=self.settings['g']
        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        feedback = []
        cmd = self.get_body_argument('cmd', default=None)

        changed = False
        if cmd=="citekey":
            self.setCitekey(item,feedback)
            # TODO should check to see if others link to citekey
            # TODO detect duplicate citekeys
            changed = True
        elif cmd=="citations":
            self.setCitations(item,feedback)
            changed = True
        elif cmd=="all":
            self.setAll(item,feedback)
            changed = True
        elif cmd=="actions":
            self.doActions(item,feedback)
            changed = True

        # redo links and FTS if changed
        if changed:
            if item['kind'] == 'Document':
                ook.relinkCitations(item)

            # TODO FTS
            # TODO need to track connected nodes before and after, and update them all
            # update the var materials
            ook.updatePostEdit(item)

        content = parsing.unparse(item)
        citekey = item.get('citekey', ook.makeCitekey(item))
        label = util.defaultNodeLabel(item)

        if len(feedback)>0 :
            message="{}".format(' '.join(feedback))
        else:
            message="No changes"


        self.render("edit.html", item=item, content=content, label=label,
                    citekey=citekey, message=feedback)


    def setCitekey(self, item,feedback):

        try:
            citekey = self.get_body_argument('citekey')
            if len(citekey)>0:
                item['citekey']=citekey
                item.save()
                feedback.append("Added citekey {}".format(citekey))
            else:
                if 'citekey' in item:
                    del item['citekey']
                    item.save()
                    feedback.append("Removed citekey")
        except Exception as msg:
            feedback.append(str(msg))
            pass

    def setCitations(self, item,feedback):

        try:
            citations = self.get_body_argument('citations')
            if len(citations) > 0:
                item['citations'] = citations
                item.save()
                feedback.append('Added citation notes')
            else:
                if 'citations' in item:
                    del item['citations']
                    item.save()
                    feedback.append('Removed citation notes')

            # TODO relink citations

        except Exception as msg:
            feedback.append(str(msg))
            pass

    def setAll(self,item, feedback):

        # TODO handle edges too

        try:
            src = self.get_body_argument('src')
            try:
                params = parsing.parse(src)
            except parsing.EditValidateError as error:
                feedback.append(formatError(error.args[0]))
                # self.render("edit.html", item=item, content=src, label=label,
                #             message=formatError(error.args[0]))
                return

            datakeys = list(item.data.keys())
            added = []
            changed = []
            deleted = []
            for key in datakeys:
                if key in parsing.skipfields or key.startswith('var_'):
                    continue
                elif key not in params:
                    deleted.append(key)
                    del item.data[key]
                elif item[key]!=params[key]:
                    changed.append(key)
                    item[key]=params[key]

            for key in params.keys():
                if key not in datakeys:
                    item[key] = params[key]
                    added.append(key)

            if len(added)>0:
                feedback.append('Added: [{}]'.format(', '.join(added)))
            if len(changed)>0:
                feedback.append('Changed: [{}]'.format(', '.join(changed)))
            if len(deleted)>0:
                feedback.append('Deleted: [{}]'.format(', '.join(deleted)))

            item.save()
            # TODO should rerun FTS caching
            # TODO update cache
            # TODO relink authors if they changed
            # TODO relink souece if that changed
        except Exception as msg:
            feedback.append(str(msg))
            pass

    # def doActions(self,item, feedback):
    #     try:
    #         actions =[]
    #         for name in ["keys","meta","people","source","citekey"]:
    #             a = self.get_body_argument(name, default=None)
    #             if a is not None:
    #                 actions.append(name)

    #         logging.debug('Got actions "%s"',str(actions))
    #         if 'keys' in actions:
    #             fnode=item.outN('n.kind == "File"', ORDER='e.data.order').one
    #             if fnode is not None:
    #                 # reextract text
    #                 fpath = item.graph.filepath(fnode)
    #                 fdir = fpath.parent
    #                 logging.info("Extacting text for %s", fpath)
    #                 result = ook.extractText(fpath, fdir/"text.txt", replace=True)
    #                 if 'error' in result:
    #                     logging.error(result['error'])

    #                 result = ook.fileInspection(fnode)
    #                 if 'error' in result:
    #                     logging.error(result['error'])

    #                 ook.copyUserKeys(result['data'], fnode)
    #                 fnode.save()

    #                 ook.copyMetaKeys(fnode,item)
    #                 item.save()

    #         if 'meta' in actions:
    #             status = ook.fetchMeta(item)
    #         if 'people' in actions:
    #             ook.linkOrCreatePeople(item)
    #         if 'source' in actions:
    #             ook.linkOrCreateSource(item)
    #         if 'citekey' in actions:
    #             item['citekey']=ook.makeCitekey(item)
    #             item.save()



    #     except Exception as msg:
    #         feedback.append(str(msg))
