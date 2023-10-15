import justpy as jp
from pathlib import Path
import shutil, time, asyncio, os
import logging
from urllib.parse import urlparse
from functools import wraps
from ook_core import ook, eek
from requests_oauthlib import OAuth2Session
import base64
#from jpcore.justpy_config import SECRET_KEY, SESSION_COOKIE_NAME
from itsdangerous import Signer
from math import ceil
from dataclasses import dataclass
import jpcore.jpconfig as jpconfig
from jpcore.justpy_config import JpConfig # this will initialise global variables


def defaults(D,**args):
    '''
    Return dict D with **args as defaults (i.e. overriden by common keys in D)
    '''
    args.update(D)
    return args

def goto(msg, url):
    msg.page.redirect=url

def setSessionId(request):
    '''
    Set session_id when bypassing JP routing
    '''
    cookie_signer = Signer(str(jpconfig.SECRET_KEY))
    session_cookie = request.cookies.get(jpconfig.SESSION_COOKIE_NAME)
    session_id = cookie_signer.unsign(session_cookie).decode("utf-8")
    request.session_id = session_id


#
# User management
#
def logout(msg):
    '''
    Logout of current session
    '''
    session = jp.app.state.sessions.get(msg.session_id,{})
    session.pop('loggedin', None)
    msg.page.redirect="/login"


def loggedin(request):
    '''
    Test if user is logged in
    Automatically login if request is from localhost
    '''
    session = jp.app.state.sessions.get(request.session_id, {})
    u = urlparse(str(request.url))
    if 'loggedin' in session:
        # User is already logged in
        logging.debug('Logged in as %s',session['loggedin'])
        return True
    elif u.netloc.split(':')[0] == 'localhost':
        # User on localhost, treat them as logged in
        logging.debug('Logged in as localhost')
        session['loggedin'] = 'localhost'
        session['name'] = 'Local'
        # TODO Clear SSL certificates for this session?
        #print(jp.config, dir(jp.config), list(jp.config.environ.keys()) )

        #jp.config('SSL_KEYFILE')=''

        return True
    else:
        # User not logged in
        session['targetpath'] = request.url.path
        logging.debug('User not loggedin')
        return False


@jp.SetRoute('/login')
def login(request):
    wp = OokPage(session_id=request.session_id)

    div = jp.Div(a=wp.content, classes="full-width row q-gutter-sm q-py-sm justify-around")

    btn = jp.QBtn(a=div,
                  icon="ion-log-in",
                  label="Login with GitHub",
                  click=githubLogin,
                  classes="q-pa-sm q-my-lg",
                  )

    return wp


def githubLogin(self, msg):
    '''
    login user using github
    '''
    session = jp.app.state.sessions.setdefault(msg.session_id,{})

    #CLIENT_ID=JpConfig.config("CLIENT_ID", cast=str)
    #AUTHORIZATION_BASE_URL=JpConfig.config("CLIENT_ID", cast=str)
    #github = OAuth2Session(client_id=jp.config('CLIENT_ID'), scope='user:email')
    github = OAuth2Session(client_id=JpConfig.config("CLIENT_ID"), scope='user:email')
    #authorization_url, state = github.authorization_url(jp.config('AUTHORIZATION_BASE_URL'))
    authorization_url, state = github.authorization_url(JpConfig.config("CLIENT_ID"))
    session['oauth_state'] = state
    msg.page.redirect = authorization_url


@jp.SetRoute('/authcallback')
def authCallback(request):
    '''
    callback from github auth
    '''
    session = jp.app.state.sessions.setdefault(request.session_id,{})
    #github = OAuth2Session(client_id, scope=scope, redirect_uri=redirect_uri, state=session.get("oauth_state"))
    #CLIENT_ID=JpConfig.config("CLIENT_ID", cast=str)
    github = OAuth2Session(JpConfig.config("CLIENT_ID"), state=session.get("oauth_state"))
    #github = OAuth2Session(jp.config('CLIENT_ID'), state=session.get("oauth_state"))
    # Ensure we are using https even behind a webserver like nginx
    url = request.url.replace(scheme='https')
    # CLIENT_SECRET=JpConfig.config("CLIENT_SECRET", cast=str)
    github.fetch_token(jp.config('TOKEN_URL'), client_secret=JpConfig.config("CLIENT_SECRET"), authorization_response=str(url))
    #github.fetch_token(jp.config('TOKEN_URL'), client_secret=jp.config('CLIENT_SECRET'), authorization_response=str(url))
    response = github.get('https://api.github.com/user').json()

    # clean up temporary state variable
    if 'oauth_state' in session:
        del session['oauth_state']

    username = response.get('login')
    allowed_users = [u.strip() for u in jp.config('ALLOWED_USERS').split(',')]
    if username in allowed_users:
        session['loggedin'] = username
        session['name'] = response.get('name', username)
        logging.info('User %s logged in via github', username)
        targetpath = session.get('targetpath','/')
        if 'targetpath' in session:
            del session['targetpath']
        return jp.redirect(targetpath)

    else:
        logging.info('User %s authenticated via github is not permitted', username)
        if 'logggedin' in session:
            del session['loggedin']
        if 'targetpath' in session:
            del session['targetpath']

        session['error'] = "Access denied"
        return jp.redirect('/login')



# TODO improve copy hack
# another approach
# var link = document.createElement('a');
# link.onclick = (function() {alert('clicked');});
def copyDiv(text):
    '''
    Has to be this way to work on Safari
    Set with inner_html
    '''

    out = f'''<div onclick="navigator.clipboard.writeText(\'{text}\')">
    <i role="img" class="material-icons q-icon">content_copy</i></div>'''

    return out


async def openDialog(self, msg):
    '''
    Generic open dialog method. The dislog must be an attribute
    '''
    self.dialog.value = True


class Link(jp.Link):
    def __init__(self, **kwargs):
        super().__init__(**defaults(
            kwargs,
        ))

async def dissmiss(self, msg):
    msg.target.show=False

async def ratingChange(self, msg):
    if msg.target.value == 0:
        if 'rating' in  msg.target.item:
            del msg.target.item['rating']
    else:
        msg.target.item['rating'] = msg.target.value

    msg.target.item.save()


theme={
    # backgrounds
    "dark"      : "#382a42", # bg-0 toolbar/sidebar
    "primary"   : "#313451", # bg-1 page bg
    "secondary" : "#4c4b6a", # bg-2  #35578a

    # text
    "info"      : "#ffffff",  # fg-0 normal info
    "positive"  : "#ffd196",  # fg-1 pop
    "negative"  : "#70a8ff",  # fg-2 subdue

    # other
    "accent"    : "#fa7d07",
    "warning"   : "#d0b56a",
}


#  .body--light a:link, .body--light a:visited, .body--light a:active {color: black;text-decoration:none;}
#  .body--dark a:link, .body--dark a:visited, .body--dark a:active {color: white;text-decoration:none;}
#  .body--light a:hover {background-color: #e6e6fa;cursor: pointer;}
#  .body--dark a:hover {background-color: #50404d;cursor: pointer;}
#
#  body.body--light {
#      color: %(info)s;
#      background-color: %(primary)s;
#  }

async def page_ready(self, msg):
    jp.run_task(
        self.run_javascript(
            '''$(document).keydown(function() {
  if(event.keyCode == 191) {
     $('[name="nodesearch"]').focus();
     return false;
  }
});'''))


class OokPage(jp.QuasarPage):
    '''
    Base page to return
    '''

    def __init__(self, **kwargs):
        self.public = False
        super().__init__(**defaults(
            kwargs,
            dark=True, # theming requires dark=True
            css=''':root {
                --q-color-dark      : %(dark)s;
                --q-color-primary   : %(primary)s;
                --q-color-secondary : %(secondary)s;
                --q-color-info      : %(info)s;
                --q-color-positive  : %(positive)s;
                --q-color-negative  : %(negative)s;
                --q-color-accent    : %(accent)s;
                --q-color-warning   : %(warning)s;
            }
            body.body--dark {
                color: %(info)s;
                background-color: %(primary)s;
            }
            a, a:visited, a:active {color: inherit; text-decoration:none;}
            //.body--dark a:hover {background-color: #50404d; cursor: pointer;}
            .body--dark a:hover {background-color: #A0A0A020; cursor: pointer;}
            //.body--dark a:hover {cursor: pointer; color: inherit; background: currentColor;opacity:0.75; }
            '''%theme,
            favicon='/img/ook.png',
        ))

        self.data = {'drawer':True, 'query':''}

        # get session data, set empty default if start of session
        session = jp.app.state.sessions.setdefault(self.session_id, {})


        d = jp.Div(a=self)
        lay = jp.QLayout(a=d,
                         view="hHh LpR fFf",
                         container=False,
                         #style="height: 100vh;",
                         #classes="shadow-2 rounded-borders"
                         )

        #
        # Header
        #
        h=jp.QHeader(a=lay, elevated=True)
        tb = jp.QToolbar(a=h, classes="bg-dark text-info")
        # Drawer button
        drawer_btn = jp.QBtn(a=tb,
                             flat=True,
                             round=True,
                             dense=True,
                             icon='menu',
                             click=self.drawerToggle)
        lnk = jp.Link(a=tb, href='/')
        jp.QImg(a=lnk,
                src="/static/img/ook.svg",
                style="height:32px;width:32px",
                classes="q-mx-sm")
        # jp.QBtn(a=tb,
        #         type="a",
        #         href="/",
        #         text="Ook",
        #         no_caps=True,
        #         )
        self.page_title=jp.QToolbarTitle(a=tb,
                                         classes="text-subtitle1",
                                         text="Ook database")
        jp.QSpace(a=tb)


        self.query = jp.QInputChange(a=tb,
                                     #outlined=True,
                                     name="nodesearch",
                                     filled=True,
                                     #standout=True,
                                     #borderless=True,
                                     clearable=True,
                                     model=[self, 'query'],
                                     #v_model="query",
                                     #label="Seach",
                                     clear_icon="close",
                                     icon="search",
                                     #classes="col-3 q-mr-sm",
                                     classes="q-mr-sm",
                                     #autofocus=True,
                                     dense=True,
                                     )
        self.query.on('change', self.search)

        # User button
        user_btn=jp.QBtn(a=tb,
                     icon="account_circle",
                     flat=True,
                     round=True,
                     dense=True)


        userloggedin = 'loggedin' in session

        if not userloggedin:
            # User not logged in
            self.page_title.text = ""
            self.title = "Login"
            user_btn.disable = True
            user_btn.show = False
            drawer_btn.disable = True
            drawer_btn.show = False

        else:
            #
            # User Menu
            #
            menu = jp.QMenu(a=user_btn)
            lis = jp.QList(a=menu)
            jp.QItem(a=lis,
                     clickable=False,
                     text=f"User: {session['loggedin']}",
                     classes="text-positive",
                     )
            qi = jp.QItem(a=lis, clickable=True,
                        v_close_popup=True,
                        click=lambda s,m:logout(m),
                        disable= not userloggedin,
                        )
            jp.QItemSection(a=qi, text="Logout")


            #
            # Drawer
            #
            self.drawer=jp.QDrawer(a=lay,
                                #v_model="drawer",
                                model=[self, "drawer"],
                                value=self.data['drawer'],
                                #side='right',
                                side='left',
                                elevated=False,
                                classes="bg-dark text-info",
                                #overlay=True,
                                width=200,
                                )
            sa = jp.QScrollArea(a=self.drawer, classes="fit")

            jp.QItemLabel(a=sa,
                        text=jp.app.state.G.dbname,
                        classes="full-width text-center text-positive text-weight-bold",
                        header=True)

            pre_list = jp.QList(a=sa)

            # self.search_dialog = SearchDialog(a=self)
            # self.search_btn = jp.QBtn(a=pre_list,
            #                           text='Search',
            #                           icon='search',
            #                           #href='/',
            #                           type='a',
            #                           flat=True,
            #                           classes="full-width",
            #                           click=openDialog,
            #                           dialog=self.search_dialog,
            #                           align="between")

            self.info_btn = jp.QBtn(a=pre_list,
                    text='DB Info',
                    icon='info',
                    href='/info',
                    type='a',
                    flat=True,
                    classes="full-width",
                    align="between")


            # Add new file button and dialog
            self.add_dialog = OokFileAddDialog(a=self,
                                        button_label='Add',
                                        title="Add Document",
                                        )
            self.add_btn = jp.QBtn(a=pre_list,
                                   text='Add Document',
                                   icon='ion-add',
                                   type='a',
                                   flat=True,
                                   classes="full-width",
                                   dialog=self.add_dialog,
                                   align="between").on('click', openDialog)

            # Full screen toggle
            jp.QBtn(a=pre_list,
                    text='Fullscreen',
                    v_model="fs_value",
                    value=False,
                    icon='ion-expand',
                    flat=True,
                    type='a',
                    classes="full-width q-ma-sm",
                    align="between",
                    click=self.fullscreenModeToggle)

            jp.QSeparator(a=pre_list)

            self.drawer_list = jp.QList(a=sa)

            self.post_list = jp.QList(a=sa)

            jp.QSeparator(a=self.post_list)



        #
        # Page content
        #
        pc = jp.QPageContainer(a=lay)

        # Banner for notifications
        self.banner = jp.QBanner(a=pc,
                                 rounded=True,
                                 classes="bg-warning text-black q-ma-lg",
                                 text="",
                                 click=dissmiss,
                                 show=False,
                                 )
        self.banner.action_slot = jp.QBtn(label="Dissmiss", color="dark")

        self.content = jp.QPage(a=pc,
                                classes="q-pa-sm",
                                )

        # Notifications .. tempremental to use
        self.notification = jp.QNotify(a=self,
                                 icon="info",
                                 color="warning",
                                 position="top-right",
                                 textColor="black",
                                 )

        # catch errors across redirects
        if 'error' in session:
            self.banner.text = session['error']
            self.banner.show = True
            del session['error']

        #self.on('page_ready', page_ready)

    async def search(self, msg):

        query = self.query.value
        jp.redirect(f'/?query={query}')
        self.value = False
        msg.page.redirect =f'/?query={query}'

    def run(self, request):
        return self

    def notify(self, message, **kwargs):
        self.notification.message = message
        for k,v in kwargs.items():
            setattr(self.notification,k,v)
        self.notification.notify=True

    def afterNotify(self, msg):
        self.notification.notify=False

    # async def dark_mode_toggle(self, msg):
    #     wp = msg.page

    #     session = jp.app.state.sessions.setdefault(msg.session_id, {})
    #     if 'darkmode' not in session:
    #         session['darkmode'] = False

    #     session['darkmode'] = not session['darkmode']

    #     msg.page.dark = session['darkmode']
    #     await msg.page.set_dark_mode(msg.page.dark)

        # msg.page.dark = wp.dark_mode_toggle.value
        # await msg.page.set_dark_mode(msg.page.dark)

    async def fullscreenModeToggle(self, msg):
        await msg.page.toggle_full_screen()

    async def drawerToggle(self, msg):
        wp = msg.page
        await wp.drawer.run_method('toggle()', msg.websocket)


class GroupChip(Link):
    '''
    Element to show group name and number of nodes connected
    '''
    def __init__(self, **args):
        super().__init__(**args)
        g = self.node
        bgcolor = g.get('bgcolor','#eeeeee')
        fgcolor = g.get('fgcolor','#010101')
        self.href = f"/view/{g['uid']}"
        c=jp.QChip(a=self,
                    square=True,
                    dense=False,
                    size="xs",
                    #icon="bookmark",
                    style=f"background-color: {bgcolor}; color: {fgcolor};",
                    #text=g['name'],
                    classes="text-caption col-min")
        jp.QAvatar(a=c, text=g.get('var_doc_count',0), color="blue-grey-3")
        jp.Span(a=c, text=g['name'])


class PersonSpan(Link):
    '''
    Element to show author or editor name, and number of publications
    '''

    def __init__(self, **kwargs):
        super().__init__(**defaults(
            kwargs,
            #classes="q-pa-xs",
        ))

        self.href=f"/view/{self.node['uid']}"
        sp=jp.Span(a=self, text=self.node['full'])

        c=jp.QBadge(a=sp,
                    align="top",
                    #square=True,
                    #dense=True,
                    size="xs",
                    classes="q-ml-xs",
                    transparent=True,
                    #outline=True,
                    text=self.node['count'],
                    #THEME
                    color="secondary",
                )
        # self.default_slot = sp

#
# Annotation
#

def getAnnotationDir(dnode):
    '''
    Get (and possily create) the directory where the annotation file will go.
    '''
    if 'annotate' not in dnode:
        raise Exception(f"Node {dnode['uid']} not marked for annotate")

    # TODO should sanitise annotate more stripNonAlum? Need to do this in UI too
    annotatedir = jp.app.state.annotatepath/dnode['annotate'].strip()

    # ensure path exists before returning it
    if not annotatedir.exists():
        annotatedir.mkdir(parents=True)

    return annotatedir

def pushAnnotated(dnode):
    '''
    Push out document files for annotation
    If already annotated push out annotated file
    '''

    G = jp.app.state.G
    adir = getAnnotationDir(dnode)

    title = dnode.get('title','Unknown Title').title()
    title = ''.join([x for x in title if (x.isalnum() or x==' ')])
    year = dnode.get('date', ["0000"])[0]

    for fnode in dnode.outN('n.kind = "File"', ORDER='e.data.order'):
        anode = fnode.outN('e.kind = "Annotated"').one
        if anode is None:
            # create a copy of the file to be annotated
            # and set anode to that copy node
            logging.debug("Creating a copy of the file to annotate")
            fpath = G.filepath(fnode)
            # copy filenode under new uid
            out = ook.addFile(G, fpath, allow_duplicates=True)
            if out['status'] == 'error':
                logging.warning("Unable to add annotation copy, error %s", out['error'])
                continue

            anode = out['node']
            G.Edge(fnode,'Annotated',anode).save()
            ook.updatePostEdit(fnode)

        name = "{} {} {}{}".format(year, title, anode['uid'], anode['ext'])
        apath = G.filepath(anode)
        shutil.copyfile(apath, adir/name)

        logging.info("Exporting: %s/%s", adir,name)

def pullAnnotated(dnode):
    '''
    Pull in any annotated versions and remove from annotation dir.
    If there is no change in annotated version remove from DB
    '''
    # collect the annotated nodes in graph for this Document
    annotatednodes = {}
    for fnode in dnode.outN('n.kind = "File"'):
        for anode in fnode.outN('e.kind = "Annotated"'):
            annotatednodes[anode['uid']] = anode

    G = jp.app.state.G
    annotatepath = jp.app.state.annotatepath
    for apath in annotatepath.glob('*/*.pdf'):
        uid = apath.stem.split()[-1]
        if uid in annotatednodes:
            fpath = G.filepath(annotatednodes[uid])
            fstat = fpath.stat()
            astat = apath.stat()
            if (ook.hashFile(fpath) != ook.hashFile(apath)) and (astat.st_mtime > fstat.st_mtime):
                # The annotated file has more recent changes than the one in DB
                logging.info("Importing: %s", apath.name)

                shutil.copyfile(apath, fpath)
                ook.addFileStats(fnode, fpath)
                fnode.save()
            # remove annotated file
            apath.unlink()

            # try and remove directory, will only work if empty
            try:
                apath.parent.rmdir()
            except:
                pass
    # If there is no change in annotation remove it
    # TODO implement ... (or is it more efficient to do it periodically?)
    # May break node deletion code if node is removed here

async def syncAnnotations():
    '''
    Scan annotations dir and import or export changed files.
    '''

    G = jp.app.state.G
    annotatepath = jp.app.state.annotatepath

    # find all pdf files to depth 1
    # filename must have the uid at the end (space separated)
    annotfiles = {}
    for apath in annotatepath.glob('*/*.pdf'):
        uid = apath.stem.split()[-1]

        # get grap node
        fnode = G.getuid(uid)

        if fnode is None:
            logging.error(f"uid of annotated file {apath} not in DB! (skipping)")
            continue

        fpath = G.filepath(fnode)

        if ook.hashFile(fpath) != ook.hashFile(apath):

            fstat = fpath.stat()
            astat = apath.stat()
            if fstat.st_mtime > astat.st_mtime:
                # copy from DB to annotate dir
                logging.info("Exporting: %s", apath.name)
                shutil.copyfile(fpath, apath)

            else:
                # copy from annotate dir to DB
                logging.info("Importing: %s", apath.name)

                shutil.copyfile(apath, fpath)
                ook.addFileStats(fnode, fpath)
                fnode.save()


async def scanInbox():
    '''
    Scan INBOX for files and import if found, then move to Trash.
    '''

    G = jp.app.state.G
    inboxpath = jp.app.state.inboxpath

    for fpath in inboxpath.glob('*'):
        # for the moment only import specific file types
        if fpath.suffix.lower() in ['.pdf','.djvu','.djv']:
            result = ook.addDocumentNodeFromFile(G, fpath)

            if result['status'] != 'error':
                dnode = result['document']
            else:
                logging.warning('Error occured, skipping %s (%s)',fpath, result['error'] )
                continue

            ook.linkOrCreatePeople(dnode)
            ook.linkOrCreateSource(dnode)
            # ook.linkOrCreateGroups(dnode, groups)
            ook.updatePostEdit(dnode)

            moveToTrash(fpath)

def moveToTrash(path):
    '''
    Move file to trash
    '''

    # TODO check other platforms handling of trash

    trashpath = jp.app.state.trashpath

    for i in range(100):
        name = f"{path.stem}_{time.time_ns()}{path.suffix}"
        tpath = trashpath/name
        if not tpath.exists():
            break
    else:
        raise Exception(f'Unable to move {path} to trash!')

    shutil.move(path.as_posix(), tpath.as_posix())

# TODO complete refactoring of node item
class NodeItem(jp.QItem):
    def __init__(self, **args):
        super().__init__(**defaults(
            args,
            classes="text-body1",
            dense=False,
            node=None,

        ))
        icon = f"/static/img/{ook.getIcon(self.node)}"

class SortOrder:
    def __init__(self, key, reverse=True):
        if type(key)==str:
            self.key = lambda n:n[key]
        else:
            self.key = key
        self.reverse = reverse


class NodeList(jp.Div):
    '''
    Widget for displaying list of nodes
    Handles pagination and sort order
    '''

    nodes_per_page = 10
    sort_orders = {
        "Document":{"Modified":SortOrder('mtime'),
                    "Created":SortOrder('ctime'),
                    "Title":SortOrder('title', False),
                    "Rating":SortOrder('rating'),
                    "Year":SortOrder(lambda n:n['date'][0])},
        "Person":{"Modified":SortOrder('mtime'),
                  "Created":SortOrder('ctime'),
                  "Family":SortOrder('family', False),
                  "Publications":SortOrder('var_doc_count')},
        "Group":{"Modified":SortOrder('mtime'),
                 "Created":SortOrder('ctime'),
                 "Name":SortOrder('name', False),
                 "Items":SortOrder('var_doc_count')},
        "Source":{"Modified":SortOrder('mtime'),
                  "Created":SortOrder('ctime'),
                  "Name":SortOrder('name', False),
                  "Items":SortOrder('var_doc_count')},
        "Missing":{"Modified":SortOrder('mtime'),
                   "Created":SortOrder('ctime'),
                   "Citekey":SortOrder('citekey'),
                   "Cites":SortOrder('var_cite_count')},
        "Any":{"Modified":SortOrder('mtime'),
               "Created":SortOrder('ctime')},
    }

    def __init__(self, **args):

        self.page = 0

        super().__init__(**defaults(
            args,
            classes="full-width row  justify-between items-start content-start",
            nodes=[],
            kind='Any',
            title="Nodes",
        ))

        maxpgs = ceil(len(self.nodes)/self.nodes_per_page)
        self.titlediv = jp.Div(a=self,
                               text=self.title,
                               classes="text-h5")

        self.pager = jp.QPagination(a=self,
                                    max=maxpgs,
                                    max_pages=6,
                                    boundary_numbers=True,
                                    color="secondary",
                                    text_color="info",
                                    active_color="negative",
                                    #classes="col-12"
                                    classes="q-mb-sm q-mr-sm",
                                    )

        self.pager.on('input', self.pagerChange)

        if self.kind == "Any":
            # See if kinds are homogeneous and we can refine sorting
            kinds = set(self.nodes.get('kind'))
            if len(kinds)==1:
                # Set the sort orders for kind
                self.kind=kinds.pop()

        self.sort_order = jp.QSelect(a=self,
                                     options=list(self.sort_orders[self.kind].keys()),
                                     value="Modified",
                                     input=self.sortOrderChange,
                                     outlined=True,
                                     classes="q-mb-sm",
                                     #label="Sort",
                                     dense=True)

        self.item_list = jp.QList(a=self,
                                  #bordered=True,
                                  separator=True,
                                  classes="col-12",
                                  )

        self.updateNodeList()
        #qis = jp.QItemSection(a=self, avatar=True, top=True, classes="q-mt-ms")

    async def pagerChange(self, msg):

        self.page = self.pager.value-1
        self.updateNodeList()

    async def sortOrderChange(self, msg):

        sortorder = self.sort_orders[self.kind][self.sort_order.value]
        self.nodes.sort(key=sortorder.key, reverse=sortorder.reverse)

        self.page = 0
        self.pager.value = 1
        self.updateNodeList()

    # def setNodes(self, nodes):

    #     self.nodes = nodes
    #     self.page = 0
    #     self.pager.value = 1
    #     self.pager.max = ceil(len(nodes)/self.nodes_per_page)
    #     self.updateNodeList()

    def updateNodeList(self):

        # clear current nodes
        self.item_list.delete_components()

        start = self.page*self.nodes_per_page
        for n in self.nodes[start:start+self.nodes_per_page+1]:
            qi = jp.QItem(a=self.item_list, classes="text-body1", dense=False)
            icon = f"/static/img/{ook.getIcon(n)}"


            if n['kind'] == 'Document':
                qis = jp.QItemSection(a=qi, avatar=True, top=True, classes="q-mt-ms")
                #av = jp.QAvatar(a=qis, size="xl")
                try:
                    lnk=Link(a=qis, href=f"/view/{n['var_file']['uid']}")
                    av = jp.QAvatar(a=lnk, square=True, size='xl')
                    jp.Img(a=av, src=icon)
                except:
                    pass
                qis = jp.QItemSection(a=qi)
                lnk=Link(a=qis, href=f"/view/{n['uid']}")
                jp.Span(a=lnk,
                        text=n.get('title','---'),
                        classes="text-left text-positive text-h6 text-weight-light",
                        #style="font-size:1.25rem;line-heigh:1rem;",
                        )

                lab = jp.QItemLabel(a=qis)
                for author in ook.getAuthorList(n):
                    PersonSpan(a=lab,
                               node=author,
                               classes="q-mr-sm text-weight-light")

                lab = jp.QItemLabel(a=qis, caption=True)
                fref = ook.formatReference(n)
                lnk = Link(a=lab, href=f"/view/{fref['uid']}")
                jp.I(a=lnk, text=fref['name'])
                jp.Span(a=lab, inner_html=f" {fref['ref']}")


                div = jp.Div(a=qis)
                if 'citations' in n:
                    jp.QIcon(a=div, name="group_work")
                if ook.getAnnotatedMain(n) is not None:
                    # File has annotated version
                    jp.QIcon(a=div, name="ion-create")
                if 'annotate' in n:
                    # File is being annotated currently
                    #THEME
                    jp.QChip(a=div, square=True, color="secondary", dense=True, text=n['annotate'], icon="ion-create")

                groups = n.outN('n.kind = "Group"')
                if len(groups)>0:
                    for g in groups:
                        GroupChip(a=div, node=g)

                qis = jp.QItemSection(a=qi, side=True, top=True)
                # jp.QCheckbox(a=qis,
                #              v_model="toggle_value",
                #              dense=True,
                #              size="xs",
                #              keep_color=True)
                rat = jp.QRating(a=qis,
                           size="1em",
                           value=n.get('rating',0),
                           #THEME
                           color="negative",
                           classes="q-py-sm")

                rat.item = n
                rat.on('input', ratingChange)


            elif n['kind'] == 'Person':
                qis = jp.QItemSection(a=qi, avatar=True, top=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=icon)

                qis = jp.QItemSection(a=qi)
                lnk=Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n.get('var_name','?'), classes="text-positive text-left text-h6 text-weight-light")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=f"Papers: {n.get('var_doc_count',0)}")



            elif n['kind'] == 'Group':
                qis = jp.QItemSection(a=qi, avatar=True, top=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=icon)

                qis = jp.QItemSection(a=qi)
                lnk=Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['name'], classes="text-positive text-left text-h6 text-weight-light")
                jp.QItemLabel(a=qis, text=f"{n.get('description','')}", classes="text-body2 q-pa-sm")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=f"Papers: {n['var_doc_count']}")



            elif n['kind'] == 'Missing':
                qis = jp.QItemSection(a=qi, avatar=True, top=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=icon)

                qis = jp.QItemSection(a=qi)
                lnk=Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['citekey'], classes="text-positive text-left text-h6 text-weight-light")
                jp.QItemLabel(a=qis, text=n['reference'], caption=True)

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=f"Cites: {n['var_cite_count']}")



            elif n['kind'] == 'Source':
                qis = jp.QItemSection(a=qi, avatar=True, top=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=icon)

                qis = jp.QItemSection(a=qi)
                lnk=Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['name'], classes="text-positive text-left text-h6 text-weight-light")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=f"Papers: {n['var_doc_count']}")

class OokDialog(jp.QDialog):
    '''
    Base dialog to get consistent style
    '''
    def __init__(self, **kwargs):
        super().__init__(**defaults(
            kwargs,
            transition_show='scale',
            transition_hide='scale',
            callback=None,
            button_label='OK',
            title="",
        ))

        self.card = jp.QCard(a=self, classes="bg-secondary text-info")
        bar = jp.QBar(a=self.card, text=self.title, classes="bg-dark")
        self.content = jp.Div(a=self.card)

        self.actions = jp.QCardActions(a=self.card, align="right")
        jp.QBtn(a=self.actions,
                flat=True,
                label="Cancel",
                v_close_popup=True,
                classes="bg-secondary text-info")
        if self.callback is not None:
            btn = jp.QBtn(a=self.actions,
                          label=self.button_label,
                          classes="bg-dark text-info")
            btn.on('click', self.callback)

    # def showDialog(self, *args):
    #     self.value=True

class SearchDialog(OokDialog):
    def __init__(self, **kwargs):
        super().__init__(**defaults(
            kwargs,
            transition_show='scale',
            transition_hide='scale',
            callback = self.search,
            title="Search",
            style="width: 700px; max-width: 80vw;",
            button_label='Search',
        ))

        self.query = jp.QInputChange(a=self.content,
                                     outlined=True,
                                     clearable=True,
                                     classes="col-6 q-ma-sm",
                                     autofocus=True,
                                     )
        self.query.on('change', self.search)


    async def search(self, msg):

        query = self.query.value
        jp.redirect(f'/?query={query}')
        self.value = False
        msg.page.redirect =f'/?query={query}'

class OokFileDialog(jp.QDialog):
    '''
    Base dialog to get consistent style
    '''
    def __init__(self, **kwargs):
        super().__init__(**defaults(
            kwargs,
            transition_show='scale',
            transition_hide='scale',
            title="File Dialog",
        ))

        card = jp.QCard(a=self, classes="bg-secondary text-info")
        # Need a form in order to upload file
        base = jp.Form(a=card, enctype='multipart/form-data', submit=self.getFile)
        bar = jp.QBar(a=base, text=self.title, classes="bg-dark")

        self.content = jp.Div(a=base)

        cas = jp.QCardSection(a=self.content)
        inf = jp.Input(a=cas, type="file", multiple=True, change=self.pickFile)
        self.file_div = jp.Div(a=cas)


        self.actions = jp.QCardActions(a=base, align="right")
        jp.QBtn(a=self.actions,
                flat=True,
                label="Cancel",
                v_close_popup=True,
                classes="bg-secondary text-info")

        self.submit_btn = jp.QBtn(a=self.actions,
                      label=self.button_label,
                      type='submit',
                      disable=True,
                      classes="bg-dark text-info")

    async def pickFile(self, msg):
        '''
        Fist step - file file to upload
        '''
        self.file_div.delete_components()
        print("-"*10, self, msg)
        for f in msg.files:
            jp.Div(a=self.file_div, text=f'{f.name} ({f.type}) {ook.humanSize(f.size)} | {f.lastModified}', classes='')
        self.submit_btn.disable = False

    async def getFile(self, msg):
        '''
        Second step = upload file
        '''

        try:
            self.submit_btn.disable = False
            jp.QSpinner(a=self.file_div)
            await msg.page.update()
            # Find the element in the form data that contains the file information
            for c in msg.form_data:
                if c.type == 'file':
                    break
            else:
                raise Exception('Could not find file data in upload form')

            # Stage files for addition on server
            dirpath = Path(f'/tmp/{msg.session_id}')
            if not dirpath.is_dir():
                dirpath.mkdir()

            # TODO Don't trust name, just grab suffix
            files = []
            for i, v in enumerate(c.files):
                apath = dirpath/v.name
                with (apath).open('wb') as f:
                    f.write(base64.b64decode(v.file_content))
                    files.append(apath)

            # Now do something with those files
            self.action(msg, files)

            # TODO clean up files and dir

        except Exception as e:
            logging.warn(e)
            session = jp.app.state.sessions.get(msg.session_id,{})
            session['error'] = e

        # Close dialog
        self.value = False
        await msg.page.reload()
        return True

    def action(self, msg, files):
        raise Exception('Must override action() method')

class OokFileAttachDialog(OokFileDialog):
    '''
    Attach a file to node (e.g. supplementary material)
    '''
    def action(self, msg, files):

        dnode = msg.page.item
        G = jp.app.state.G

        for apath in files:
            result = ook.addFile(G, apath)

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

            G.Edge(dnode,'Attached',fnode, order=order+1).save()

            logging.info("Attached file")

class OokFileAddDialog(OokFileDialog):
    '''
    Add new file to DB
    '''
    def action(self, msg, files):
        G = jp.app.state.G

        for filepath in files:
            if not filepath.exists():
                logging.warning('file {} does not exist, skipping'.format(filepath))
                raise Exception('file {} does not exist, skipping'.format(filepath))

            result = ook.addDocumentNodeFromFile(G, filepath)

            if result['status'] != 'error':
                dnode = result['document']
            else:
                logging.warning('Error occured, skipping %s (%s)',filepath, result['error'] )
                raise Exception('Error occured, skipping %s (%s)',filepath, result['error'] )

            ook.linkOrCreatePeople(dnode)
            ook.linkOrCreateSource(dnode)
            ook.updatePostEdit(dnode)

            #logging.info("Attached file")
