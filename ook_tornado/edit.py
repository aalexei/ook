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

        content = ook.unparse(item)
        # TODO handle edges too
        label = util.defaultNodeLabel(item)

        self.render("edit.html", item=item, content=content, label=label, message='')

    def post(self, uid):

        g=self.settings['g']
        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)
        # TODO handle edges too
        label = util.defaultNodeLabel(item)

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

        summary = []
        if len(added)>0:
            summary.append('Added: [{}]'.format(', '.join(added)))
        if len(changed)>0:
            summary.append('Changed: [{}]'.format(', '.join(changed)))
        if len(deleted)>0:
            summary.append('Deleted: [{}]'.format(', '.join(deleted)))

        if len(summary)==0 :
            self.render("edit.html", item=item, content=src, label=label,
                        message="No changes", message_type="is-warning")

        else:
            item.save()
            # XXX should rerun FTS caching
            # XXX update cache
            self.render("edit.html", item=item, content=src, label=label,
                        message="{}".format(' '.join(summary)), message_type="is-success")
