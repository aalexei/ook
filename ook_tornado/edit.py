import tornado.ioloop
import tornado.web
from ook_core import ook
from . import util
import logging

def formatError(error):
    out = []
    for k,v in error.items():
        out.append('<div>{}</div>'.format(k+': '+'; '.join(v)))

    return ' '.join(out)


class Handler(tornado.web.RequestHandler):
    def get(self, uid):
        g=self.settings['g']


        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        cmd = self.get_argument('cmd', default=None)
        logging.info('Got command "%s"',cmd)
        if cmd in ['meta','metalink']:
            status = ook.fetchMeta(item)
        if cmd in ['relinkpeople','relink','metalink']:
            ook.linkOrCreatePeople(item)
        if cmd in ['relinksource','relink','metalink']:
            ook.linkOrCreateSource(item)
        if cmd == 'getMetaKeys':
            f=item.outN('n.kind == "File"', ORDER='e.data.order').one
            if f is not None:
                ook.copyMetaKeys(f,item)

        content = ook.unparse(item)
        # TODO handle edges too
        label = util.defaultNodeLabel(item)

        citekey = item.get('citekey', ook.makeCitekey(item))

        self.render("edit.html", item=item, content=content, label=label,
                    citekey=citekey, message='')

    def post(self, uid):

        g=self.settings['g']
        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)
        label = util.defaultNodeLabel(item)

        summary = []
        try:
            citekey = self.get_body_argument('citekey')
            if len(citekey)>0:
                item['citekey']=citekey
                item.save()
                summary.append("Added citekey {}".format(citekey))
            else:
                if 'citekey' in item:
                    del item['citekey']
                    item.save()
                    summary.append("Removed citekey")
        except:
            pass

        try:
            citations = self.get_body_argument('citations')
            if len(citations) > 0:
                item['citations'] = citations
                item.save()
                summary.append('Added citation notes')
            else:
                if 'citations' in item:
                    del item['citations']
                    item.save()
                    summary.append('Removed citation notes')

            # TODO relink citations

        except:
            pass

        
        # TODO handle edges too

        try:
            src = self.get_body_argument('src')

            try:
                params = ook.parse(src)
            except ook.EditValidateError as error:
                self.render("edit.html", item=item, content=src, label=label,
                            message=formatError(error.args[0]), message_type="is-danger")

            datakeys = list(item.data.keys())
            added = []
            changed = []
            deleted = []
            for key in datakeys:
                if key in ook.skipfields:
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
                summary.append('Added: [{}]'.format(', '.join(added)))
            if len(changed)>0:
                summary.append('Changed: [{}]'.format(', '.join(changed)))
            if len(deleted)>0:
                summary.append('Deleted: [{}]'.format(', '.join(deleted)))

            item.save()
            # XXX should rerun FTS caching
            # XXX update cache
        except:
            pass

        content = ook.unparse(item)
        citekey = item.get('citekey', ook.makeCitekey(item))

        if len(summary)>0 :
            message="{}".format(' '.join(summary))
        else:
            message="No changes"

        self.render("edit.html", item=item, content=content, label=label,
                    citekey=citekey, message=message)
