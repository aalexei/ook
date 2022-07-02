import justpy as jp
import json, string, re, logging
import asyncio
from pydantic import ValidationError
from urllib.parse import urlsplit, urlparse
import starlette
from . import base
from ook_core.ook import (OokGraph, getAuthorList, formatReference,
                          stripNonAlnum, formatCrossrefRef, getAnnotatedMain,
                          linkOrCreateGroups, delinkGroups, updatePostEdit,
                          )

from ook_core import parsing, ook, bibtex
from .jppdfembed import Pdfembed

async def show(self, msg):
    print('SHOW ', self, '\n', msg)
    return True

def formatError(error):
    out = []
    print(error)
    for k in error:
    # for k,v in error.items():
        #out.append('<div>{}</div>'.format(k+': '+'; '.join(v)))
        out.append('<div>{}</div>'.format(k))

    #return ' '.join(out)
    return(str(error.json()))

# async def filePageReady(self, msg):
#     wp = msg.page
#     cmd = '''
#             //document.addEventListener('DOMContentLoaded', function () {
#             document.addEventListener("adobe_dc_view_sdk.ready", function () {
#                 // Create embedded view
#                 var adobeDCView = new AdobeDC.View({
#                     clientId: clientId,
#                     divId: "adobe-dc-view"
#                 });

#                 // Show the file
#                 var previewFilePromise = adobeDCView.previewFile(
#                     {
#                         content: { promise: fetchPDF(urlToPDF) },
#                         metaData: { fileName: PDFfilename }
#                     },
#                     viewerOptions
#                 );

#                 adobeDCView.registerCallback(
#                     AdobeDC.View.Enum.CallbackType.SAVE_API,
#                     function (metaData, content, options) {
#                         var uint8Array = new Uint8Array(content);
#                         var blob = new Blob([uint8Array], { type: 'application/pdf' });
#                         formData = new FormData();
#                         //var pdfFilename = urlToPDF.split("/").slice(-1)[0];
#                         //pdfFilename = pdfFilename.split(".")[0] + "-" + uuidv4() + ".pdf";
#                         //formData.append('pdfFile', blob, pdfFilename);
#                         formData.append('pdfFile', blob, PDFfilename);

#                         //var zipFileName = pdfFilename.replace(".pdf", ".zip");

#                         fetch("/editedpdf", {
#                             method: 'POST',
#                             body: formData,
#                         }).then(
#                                 function (response) {
#                                     if (response.status == 200) {

#                                     }});

#                         return new Promise((resolve, reject) => {
#                             resolve({
#                                 code: AdobeDC.View.Enum.ApiResponseCode.SUCCESS,
#                                 data: {metaData: { fileName: PDFfilename }}
#                             });
#                         });
#                     },
#                     saveOptions
#                 );

#             });
#             //});

#             '''

#     await wp.run_javascript(cmd)

async def attachFile(self, msg):
    wp = msg.page
    print('SHOW ', self, '\n', msg)
    wp.attach_file_dialog.value = False
    return True

#
# Annotation dialog controls
#
class SuggestionsTable(jp.QTable):
    '''
    Table to hold suggestions for annotation folders or groups
    '''
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.columns = [{'name':'name', 'field':'name', 'align':'left'}]
        self.data = [{'name':n} for n in self.suggestions]

        self.row_key='name'
        self.selection="single"
        self.hide_header=True
        self.dense=True
        self.flat=True
        self.virtual_scroll=True
        self.pagination={'rowsPerPage':0}
        self.hide_bottom=True
        self.style="height:40vh;"
        self.virtual_scroll=True

        self.on('update:selected', self.callback)

async def annotateClicked(self, msg):
    '''
    Open annotate dialog
    '''
    wp = msg.page
    G = jp.app.state.G

    wp.annotate = wp.item.get('annotate', '')

    annots = G.fetch('[n:Document]', WHERE='n.data.annotate IS NOT NULL')
    folders = set()
    for an in annots:
        folders.add(an['annotate'])
    wp.annotate_folders = folders

    wp.annotate_dialog.value = True

async def annotateDialogChange(self, msg):
    '''
    Annotate dialog changed
    '''
    etype = msg.event_type
    wp = msg.page
    folders = wp.annotate_folders

    if etype == 'keypress':
        value = msg.value
        if 'key_data' in msg and msg.key_data.key == 'Enter':
            # set annotate
            wp.annotate = value
            # clear input
            wp.annotate_input.value=''
        else:
            if value!='':
                suggestions = set(f for f in folders if re.search(value,f,re.I))

    # elif etype == 'remove':
    #     # remove folder
    #     value = msg.target.label

    #     if value in wp.groupnames:
    #         wp.groupnames.remove(value)
    #         suggestions.add(value)

    elif etype == 'update:selected':
        # add folder from suggested
        value = msg.value[0]['name']

        wp.annotate = value

    suggestions = wp.annotate_folders-set([wp.annotate])

    wp.annotate_folder_div.text = wp.annotate

    wp.annotate_suggestions_div.delete_components()
    SuggestionsTable(a=wp.annotate_suggestions_div,
                     suggestions=suggestions,
                     callback=annotateDialogChange)

async def annotateSet(self, msg):
    '''
    Set new annotate state
    '''
    annotate = msg.page.annotate
    if annotate == '':
        annotate = None
    item = msg.page.item
    item_annotate = item.get('annotate', None)
    if annotate == item_annotate:
        logging.info(f'annotation unchnaged')
    elif annotate is not None and item_annotate is None:
        logging.info(f'new annotate to "{annotate}"')
        item['annotate'] = annotate
        item.save()
        base.pushAnnotated(item)
    elif annotate is None and item_annotate is not None:
        logging.info(f'remove annotate from "{item_annotate}"')
        del item['annotate']
        item.save()
        base.pullAnnotated(item)
    else:
        logging.info(f'annotate changed from "{item_annotate}" to "{annotate}"')
        item['annotate'] = annotate
        item.save()
        base.pullAnnotated(item)
        base.pushAnnotated(item)

    await msg.page.reload()


#
# Group dialog controls
#
class GroupDialogGroups(jp.Div):
    '''
    Represent the current groups as a list of chips
    '''
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for g in self.groups:
            jp.QChip(a=self,
                     label=g,
                     removable=True
                     ).on('remove', groupDialogChange)

async def groupsClicked(self, msg):
    '''
    Open the group editing dialog
    '''
    wp = msg.page
    G = jp.app.state.G
    groups = wp.item.outN('n.kind = "Group"')
    wp.groupnames=set(n['name'] for n in groups)
    allgroups = G.fetch('(n:Group)')
    wp.allgroupnames = set(n['name'] for n in allgroups)

    # reset the group widgets
    suggestions = wp.allgroupnames-wp.groupnames
    wp.groups_div.delete_components()
    GroupDialogGroups(a=wp.groups_div, groups=wp.groupnames)
    await wp.groups_div.update()

    wp.group_suggestions_div.delete_components()
    SuggestionsTable(a=wp.group_suggestions_div,
                     suggestions=suggestions,
                     callback=groupDialogChange)

    wp.group_dialog.value = True


async def groupDialogChange(self, msg):
    '''
    Changes in the group editing dialog
    '''
    etype = msg.event_type
    wp=msg.page

    suggestions = wp.allgroupnames-wp.groupnames

    print(msg)

    #if etype == 'change':
    if etype == 'keypress':
        value = msg.value
        if 'key_data' in msg and msg.key_data.key == 'Enter':
            # Add a new group
            if value not in wp.groupnames:
                wp.groupnames.add(value)
                if value in suggestions:
                    suggestions.remove(value)
            # clear input
            wp.group_input.value=''
            #await wp.group_input.update()
            # TODO fix clearing the input
        else:
            if value!='':
                # update the suggestions table
                suggestions = set(g for g in suggestions if re.search(value,g,re.I))

    elif etype == 'remove':
        # remove one of the groups
        value = msg.target.label

        if value in wp.groupnames:
            wp.groupnames.remove(value)
            suggestions.add(value)

    elif etype == 'update:selected':
        # add group from suggested
        value = msg.value[0]['name']

        if value not in wp.groupnames:
            wp.groupnames.add(value)
            if value in suggestions:
                suggestions.remove(value)


    # update the UI elements
    wp.groups_div.delete_components()
    GroupDialogGroups(a=wp.groups_div, groups=wp.groupnames)
    await wp.groups_div.update()

    wp.group_suggestions_div.delete_components()
    SuggestionsTable(a=wp.group_suggestions_div,
                     suggestions=suggestions,
                     callback=groupDialogChange)

async def groupsSet(self, msg):
    '''
    Set the new groups
    '''
    wp = msg.page
    new_group_names = wp.groupnames
    item = msg.page.item
    current_groups = item.outN('n.kind = "Group"')
    current_group_names = set([g['name'] for g in current_groups])
    groups_to_add = new_group_names-current_group_names
    groups_to_remove = current_group_names-new_group_names

    linkOrCreateGroups(item, groups_to_add)
    delinkGroups(item, groups_to_remove)
    updatePostEdit(item)

    logging.info(f'Added groups:{groups_to_add}, Remobed groups:{groups_to_remove}')
    await msg.page.reload()


async def doActions(self, msg):
    '''
    Perform a set of user triggered actions on item
    '''

    wp = msg.page
    # actions: 'extract', 'fetch', 'people', 'source', 'citekey'
    actions = wp.actions_group.value
    logging.debug('Got actions "%s"',str(actions))
    item = wp.item

    if 'extract' in actions:
        fnode=item.outN('n.kind == "File"', ORDER='e.data.order').one
        if fnode is not None:
            # reextract text
            fpath = item.graph.filepath(fnode)
            fdir = fpath.parent
            logging.info("Extacting text for %s", fpath)
            result = ook.extractText(fpath, fdir/"text.txt", replace=True)
            if 'error' in result:
                logging.error(result['error'])

            result = ook.fileInspection(fnode)
            if 'error' in result:
                logging.error(result['error'])

            ook.copyUserKeys(result['data'], fnode)
            fnode.save()

            ook.copyMetaKeys(fnode,item)
            item.save()

    if 'fetch' in actions:
        status = ook.fetchMeta(item)
    if 'people' in actions:
        ook.linkOrCreatePeople(item)
    if 'source' in actions:
        ook.linkOrCreateSource(item)
    if 'citekey' in actions:
        item['citekey']=ook.makeCitekey(item)
        item.save()

    wp.actions_dialog.value = False
    await msg.page.reload()

async def docClicked(self, msg):
    wp = msg.page

    uid = msg['value'][0]['uid']
    wp.redirect = f'/view/{uid}'

async def bulkeditOpen(self, msg):
    wp = msg.page
    wp.bulkedit_input.value=parsing.unparse(wp.item)
    wp.bulkedit_dialog.value = True

async def bulkeditSave(self, msg):
    wp = msg.page
    item = wp.item
    #wp.bulkedit_input.value=parsing.unparse(wp.item)

    try:
        params = parsing.parse(wp.bulkedit_input.value)
    except ValidationError as error:
        el =  wp.bulkedit_errordialog.errorlist
        el.delete_components()
        for e in error.errors():
            ei = jp.QItem(a=el)
            eis = jp.QItemSection(a=ei)
            jp.QItemLabel(a=eis, text=e['loc'])
            jp.QItemLabel(a=eis, text=e['msg'], caption=True)

        wp.bulkedit_errordialog.value = True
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

    feedback = []
    if len(added)>0:
        feedback.append('Added: [{}]'.format(', '.join(added)))
    if len(changed)>0:
        feedback.append('Changed: [{}]'.format(', '.join(changed)))
    if len(deleted)>0:
        feedback.append('Deleted: [{}]'.format(', '.join(deleted)))

    if len(feedback)==0:
        feedback = "No changes"
    else:
        feedback = ' '.join(feedback)

    item.save()

    wp.bulkedit_dialog.value = False

    #await reloadnotify(wp, feedback)
    # TODO this kills the notification: (how to fix)


    # wp.banner.text = feedback
    # wp.banner.show = True

    logging.info(feedback)
    msg.page.notification.caption = feedback
    msg.page.notification.notify = True

    # await asyncio.sleep(5)

    await msg.page.reload()

    #msg.page.banner.text = feedback
    #msg.page.banner.show = True
    return True


# async def reloadnotify(wp, feedback):
#     await wp.reload()
#     wp.banner.text = feedback
#     wp.banner.show = True

#     wp.notification.caption = feedback
#     wp.notification.notify = True

async def deleteOpen(self, msg):
    '''
    Open the group editing dialog
    '''
    wp = msg.page
    item = wp.item
    G = jp.app.state.G
    wp.delete_dialog.content.delete_components()

    # TODO present local graph so user can adjust what gets deleted

    actions = [{'action':'delete', 'node':item, 'desc':'Delete current item'}]

    if item['kind']=='Document':
        # Attached files should be deleted.
        # Also any annotated files
        # Should remove from annotation too

        if 'annotate' in item:
            actions.append({'action':'', 'node':item, 'desc':'Remove file from annotation dir'})

        for fnode in item.outN('n.kind = "File"'):
            actions.append({'action':'delete', 'node':fnode, 'desc':'Delete attached file'})

            for anode in fnode.outN('e.kind = "Annotated"'):
                actions.append({'action':'delete', 'node':anode, 'desc':'Delete annotated File'})

        # Attached Missing (if to be orphaned)
        for mnode in item.outN('n.kind = "Missing"'):
            if mnode.bothE(COUNT=True)==1:
                actions.append({'action':'delete', 'node':mnode, 'desc':'Delete orphaned "Missing" node '})

    nedges = item.bothE(COUNT=True)

    cas = jp.QCardSection(a=wp.delete_dialog.content)
    jp.Div(a=cas, text="Actions to perform:", classes="q-mt-none q-pt-none text-body2")
    ql = jp.QList(a=cas, dense=True)
    jp.QItem(a=ql, text=f"Delete {nedges} Edges")
    for d in actions:
        jp.QItem(a=ql, text=f"{d['desc']}")

    wp.delete_dialog.value = True

    # TODO PostEdit update

async def addOpen(self, msg):
    '''
    Open the group editing dialog
    '''
    wp = msg.page
    G = jp.app.state.G

    wp.add_dialog.value = True


class ItemView(jp.QDiv):
    def __init__(self, item):
        super().__init__()

        jp.Div(a=self, classes="text-h2", text=item['uid'])

# async def page_grid_ready(self, msg):
#     page = msg.page
#     page.grid.run_api('sizeColumnsToFit()', page)


def cleanTitle(text):
    '''
    strip out characters like "\n"
    '''
    allowed = string.ascii_letters+string.digits+' '+string.punctuation
    return ''.join(x for x in text if x in allowed)

def augmentcontext(contexts, currentkey, g):
    '''
    Resolve citations. contexts is a list of citation contexts.
    Citations are marked as ==citekey
    '''

    # N.B. Justpy's parse_html() can't cope with multiple top-level text sequences
    # so wrap everything in <spans>'s

    htmlcontexts = []
    for text in contexts:
        text = re.sub('=='+currentkey, '</span><q-icon name="lens" color="primary"></q-icon><span>', text)
        for i,ref in enumerate(re.findall('==\w+', text)):
            node = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=ref[2:]).one
            if node is not None:
                text = re.sub(ref, f'</span><a style="text-decoration:none;" href="/view/{node["uid"]}"><q-icon name="lens" color="positive"><q-tooltip>{node["title"]}</q-tooltip></q-icon></a><span>', text)
            else:
                text = re.sub(ref, f'</span><a style="text-decoration:none;" href="/citekey/{ref[2:]}"><q-icon name="lens" color="negative"><q-tooltip>{ref[2:]}</q-tooltip></q-icon></a><span>', text)

        text = f'<span>{text}</span>'
        htmlcontexts.append(text)

    return htmlcontexts

def createDocTable(docs):


    # scroll = jp.QScrollArea(style='width:100%;height:400px;')
    # li = jp.QList(a=scroll)
    # for d in docs:
    #     qi = jp.QItem(a=li, dense=True)
    #     qis = jp.QItemSection(a=qi)
    #     jp.QItemLabel(a=qis, text=d.get('title','?'))


    # tab = scroll

    data = [{
        'uid':d['uid'],
        'year':d.get('date',[0])[0],
        'title':d.get('title','?'),
        'rating':d.get('rating',''),
        'type':d.get('type',''),
        'authors':', '.join([a['family'] for a in getAuthorList(d)]),
    } for d in docs]

    columns = [
        {'name':'year', 'field':'year', 'label':'Year', 'align':'left', 'sortable': True},
        {'name':'rating', 'field':'rating', 'label':'Rating', 'align':'left', 'sortable': True},
        {'name':'type', 'field':'type', 'label':'Type', 'align':'left', 'sortable': True},
        {'name':'authors', 'field':'authors', 'label':'Authors', 'align':'left', 'sortable': True},
        {'name':'title', 'field':'title', 'label':'Title', 'align':'left', 'sortable': True},
    ]

    tab = jp.QTable(#a=row,
                    title='%d publications in DB:'%len(docs),
                    row_key='uid',
                    classes='col',
                    columns=columns,
                    wrap_cells=True,
                    selection="single",
                    dense=True,
                    rows_per_page_options=[10,20,40,0],
                    pagination={'rowsPerPage':10, 'sortBy':'year', 'descending':True},
                    data=data)

    # XXX this is an ugly hack since its the only exposed event we can see
    tab.on('update:selected', docClicked)


    # options = {
    #     'defaultColDef':{
    #         'sortable': True,
    #         'resizable': True,
    #         #'width':100,
    #         #'editable': True,
    #         'filter': 'agTextColumnFilter',
    #         'floatingFilter': True,
    #         'flex':1,
    #         'cellClass':'text-white',
    #     },
    #     'columnDefs':[
    #         {'headerName':'Year', 'field':'year', 'sort':'desc'},
    #         {'headerName':'Title', 'field':'title'},
    #         {'headerName':'Rating', 'field':'rating'},
    #         ],
    #     'rowData':data,
    #     }
    # tab = jp.AgGrid(#a=row,
    #     options=options,
    #     style='height: 200px; width: 100%; margin: 0.25em',
    #     theme='ag-theme-alpine-dark')
    # tab.html_columns = [1]

    #wp.on('page_ready', page_grid_ready)



    return tab

async def filePageReady(self, msg):
    pdfview = msg.page.pdfview
    await pdfview.run_method(f'''
    renderPdf("{pdfview.pdf_url}", "{pdfview.pdf_name}");
    ''', msg.websocket)

            # PDFfilename =
#     # initialDoc: 'http://localhost:8000/file/%s',
#     # cmd = """
#     # WebViewer({
#     #     path: 'http://localhost:8000/static/lib',
#     #     licenseKey: 'dcDVG45jqfuisi3N2mHF',
#     #     initialDoc: 'http://localhost:8000/file/%s',
#     # }, document.getElementById('viewer')).then(instance => {
#     #     const { documentViewer } = instance;
#     #     });
#     # """%wp.item['uid']

# #     cmd = """
# #     pdfjsLib.GlobalWorkerOptions.workerSrc =
# #   "https://mozilla.github.io/pdf.js/build/pdf.worker.min.js";
# # pdfjsLib.getDocument('http://localhost:8000/file/%s').promise.then(doc => {
# #   console.log(`This document has ${doc._pdfInfo.numPages} pages.");
# # });
# #     """%wp.item['uid']

#     # "localhost" client id: 31f06deb7bdf42ddb058dfc36613230b

#     cmd = """
#     document.addEventListener("adobe_dc_view_sdk.ready", function(){
#         var adobeDCView = new AdobeDC.View({clientId: "a090b57499074340b92453a7a29f1f6a", divId: "adobe-dc-view"});
#         adobeDCView.previewFile({
#             metaData:{fileName: "Paper.pdf"}
#         }, {});
#     });
#     """%wp.item['uid']

#     # "http://localhost:8000/file/%s"
#     #print(cmd)
#     await wp.run_javascript(cmd)

@jp.SetRoute('/file/{uid}')
async def servepdf(request):
    if not base.loggedin(request):
       return jp.redirect('/login')

    G = jp.app.state.G
    uid = request.path_params.get('uid')

    item=G.getuid(uid)
    full_path = G.filepath(item)

    with full_path.open('rb') as fp:
        data = fp.read()

    return starlette.responses.Response(
        content=data,
        #headers={'Content-Disposition':'attachment; filename="name.pdf"'},
        media_type='application/pdf'
    )

async def copyCitekey(self, msg):
    await msg.page.run_javascript(f"navigator.clipboard.writeText('{msg.target.href}')")

@jp.SetRoute('/view/{uid}')
def view(request):
    if not base.loggedin(request):
        return jp.redirect('/login')

    G = jp.app.state.G
    uid = request.path_params.get('uid')

    item=G.getuid(uid)

    if item is None:
        raise Exception('No item with requested uid')

    wp = base.OokPage(title="Ook Item", data={}, session_id=request.session_id)
    wp.item = item

    kind = item['kind']


    if kind=='Document':

        #
        # Titles
        #
        title = item.get('title','---')
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        #av=jp.QAvatar(a=row, square=True, size="md")
        #jp.Img(a=av, src=f"/static/img/{item['var_file']['icon']}")
        jp.Div(a=row, classes="text-h4 q-pa-sm", text=title, dense=True)
        wp.page_title.text=title
        wp.title=cleanTitle(title)

        #
        # Authors
        #
        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        for author in getAuthorList(item):
            base.PersonSpan(a=row, node=author, classes="q-pa-none q-mr-sm text-h5")

        #
        # Citekey and ref
        #
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        if 'citekey' in item:
            chip=jp.QChip(a=row,
                          color="gray",
                          square=True,
                          classes="col-min text-body2",
                          )
            av = jp.QAvatar(a=chip)
            jp.QBtn(a=av,
                    icon="content_copy",
                    href=f"ook:{item['citekey']}",
                    click=copyCitekey,
                    flat=True,
                    dense=True)
            jp.Span(a=chip, text=f"ook:{item['citekey']}")
        fref = formatReference(item)
        ref = f"<i>{fref['name']}</i>, {fref['ref']}"
        jp.Div(a=row, classes="text-h6 col-min q-pa-sm", inner_html=ref)

        if 'doi' in item:
            chip = jp.QChip(a=row, square=True)
            jp.QAvatar(a=chip, text="doi", color="black", style="color:white;")
            jp.Link(a=chip,
                    href=f"https://doi.org/{item['doi']}",
                    text=item['doi'],
                    style="text-decoration:none;",
                    classes="col-min text-body2",
                    color="gray")

        #
        # Symbols
        #
        row = jp.Div(a=wp.content, classes="row fit items-center text-body1 q-px-sm")
        if 'citations' in item:
            jp.QIcon(a=row, name="group_work", classes="q-px-md")
        if getAnnotatedMain(item) is not None:
            jp.QIcon(a=row, name="ion-create", classes="q-px-sm")

        #
        # Rating
        #
        rat = jp.QRating(a=row,
                         value=item.get('rating',0),
                         classes="q-mx-sm",
                         size="sm",
                         color="indigo-4")
        rat.item = item
        rat.on('input', base.ratingChange)

        #
        # Annotation
        #
        if 'annotate' in item:
            aname = item['annotate']
        else:
            aname = None
        jp.QBtn(a=row,
                label=aname,
                icon_right="ion-create",
                classes="q-mx-sm",
                no_caps=True,
                color="indigo-4",
                ).on('click', annotateClicked)

        #
        # Annotate dialog
        #
        wp.annotate_dialog = jp.QDialog(a=wp, persistent=True)
        card = jp.QCard(a=wp.annotate_dialog)
        sec = jp.QCardSection(a=card)

        div = jp.Div(a=sec, classes="text-h6 q-mb-sm")
        jp.Span(a=div, text="Folder: ")
        wp.annotate_folder_div = jp.Span(a=div, text=item.get('annotate', ''))

        wp.annotate_input = jp.QInput(a=sec, filled=True, value="")
        wp.annotate_input.on('keypress', annotateDialogChange)

        wp.annotate_suggestions_div = jp.Div(a=sec)

        # collect annotation folders currently in use
        annots = G.fetch('[n:Document]',WHERE='n.data.annotate IS NOT NULL')
        folders = set()
        for an in annots:
            folders.add(an['annotate'])

        SuggestionsTable(a=wp.annotate_suggestions_div,
                         suggestions=list(folders),
                         callback=annotateDialogChange)

        ac = jp.QCardActions(a=card, align="right", classes="text-primary")
        jp.QBtn(a=ac, flat=True, label="Cancel", v_close_popup=True, color="primary")
        jp.QBtn(a=ac, label="OK", v_close_popup=True, color="primary").on('click', annotateSet)


        #
        # Groups
        #
        jp.QBtn(a=row,
                icon="ion-pricetag",
                padding="xs",
                classes="q-mx-sm",
                color="indigo-4",
                ).on('click',groupsClicked)

        groups = item.outN('n.kind = "Group"')
        for g in groups:
            base.GroupChip(a=row, node=g)

        #
        # Groups dialog
        #
        wp.group_dialog = jp.QDialog(a=wp,
                                     persistent=True,
                                     )

        card = jp.QCard(a=wp.group_dialog)

        wp.groupnames=set(g['name'] for g in groups)
        allgroups = G.fetch('(n:Group)')
        wp.allgroupnames = set(n['name'] for n in allgroups)

        sec = jp.QCardSection(a=card)
        jp.QItemLabel(a=sec, overline=True, text="Groups")
        wp.groups_div = jp.Div(a=sec)
        GroupDialogGroups(a=wp.groups_div, groups=wp.groupnames)

        sec = jp.QCardSection(a=card)
        jp.QItemLabel(a=sec, overline=True, text="Add")
        wp.group_input = jp.QInput(a=sec, filled=True, value="")
        wp.group_input.on('keypress', groupDialogChange)

        wp.group_suggestions_div = jp.Div(a=sec)
        suggestions = wp.allgroupnames - wp.groupnames
        SuggestionsTable(a=wp.group_suggestions_div,
                         suggestions=suggestions,
                         callback=groupDialogChange)

        ac = jp.QCardActions(a=card, align="right", classes="text-primary")
        jp.QBtn(a=ac, flat=True, label="Cancel", v_close_popup=True, color="primary")
        jp.QBtn(a=ac, label="OK", v_close_popup=True, color="primary").on('click', groupsSet)


        #
        # Abstract
        #
        row = jp.Div(a=wp.content, classes="row fit justify-center q-px-sm")
        jp.Div(a=row,
            classes="text-body1 q-pa-sm col-11 text-justify",
            text=item.get('abstract',''),
            )

        #
        # Files
        #
        row = jp.Div(a=wp.content, classes="row fit justify-center q-px-sm")
        files = []
        for f in item.outN('n.kind=="File"', ORDER='e.data.order'):
            files.append(f)
            for af in f.outN('e.kind=="Annotated"'):
                af['_annotated'] = True
                if 'role' in f and 'role' not in af:
                    # TODO this should be fixed elsewhere
                    af['role'] = f['role']
                if 'pages' in f and 'pages' not in af:
                    # TODO this should be fixed elsewhere
                    af['pages'] = f['pages']
                files.append(af)

        for f in files:
            c = jp.QCard(a=row, classes="q-ma-sm")
            csh = jp.QCardSection(a=c, horizontal=True)
            if '_annotated' in f:
                csv = jp.QCardSection(a=csh, vertical=True, classes="bg-teal-4 text-white")
            else:
                csv = jp.QCardSection(a=csh, vertical=True, classes="bg-indigo-4 text-white")
            cs = jp.QCardSection(a=csv, horizontal=True, classes="items-center")
            jp.QIcon(a=cs, name="ion-document", size="md")
            jp.Div(a=cs, text=f['mime_type'])
            cs = jp.QCardSection(a=csv, classes="q-pa-xs text-center")
            jp.Div(a=cs, text=f"{f.get('role','(Main)')} ")
            jp.Div(a=cs, text=f"{f.get('pages',0)} pages")
            if '_annotated' in f:
                jp.Div(a=cs, text='(Annotated)')
            else:
                jp.Div(a=cs, text='(Original)')
            # jp.QSeparator(a=c)
            cs = jp.QCardActions(a=csh, vertical=True, classes="justify-around q-px-md")
            jp.QBtn(a=cs, type="a", href=f"/file/{f['uid']}", icon="ion-download", flat=True)
            if '_annotated' in f:
                jp.QBtn(a=cs, type="a", href=f"/view/{f['uid']}", icon="ion-eye", flat=True)


        #
        # Other info
        #
        row = jp.Div(a=wp.content, classes="row fit justify-center q-px-sm")
        lst = jp.QList(a=row, bordered=True, classes="col")

        #
        # Incomming citations
        #
        incites = item.inE('e.kind = "Cite"')
        ex = jp.QExpansionItem(a=lst, expand_separator=True, label=f"{len(incites)} Citations In")
        lst2 = jp.QList(a=ex, separator=True, classes="col")
        for i,e in enumerate(incites):
            nn = e.start

            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi)
            jp.QItemLabel(a=qis, text=nn.get('citekey', ''), header=True)

            contexts = e.get('context',[])
            contexts = augmentcontext(contexts, item.get('citekey','unknowncitekey'), G)
            for context in contexts:
                qi = jp.QItem(a=lst2)
                qis = jp.QItemSection(a=qi)
                jp.parse_html(context, a=qis)

        #
        # Outgoing citations
        #
        outcitations = set()
        for e in item.outE('e.kind = "Cite"'):
            if 'context' in e:
                contexts = e.get('context',[])
                contexts = augmentcontext(contexts, item.get('citekey','unknowncitekey'), G)
                for txt in contexts:
                    outcitations.add(txt)
        ex = jp.QExpansionItem(a=lst, expand_separator=True, label=f"{len(outcitations)} Citations Out")
        lst2 = jp.QList(a=ex, separator=True, classes="col")
        for c in outcitations:
            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi)
            p=jp.parse_html(c, a=qis)

        #
        # References
        #
        refs  = item.get('references',[])
        ex = jp.QExpansionItem(a=lst, expand_separator=True, label=f"{len(refs)} References")
        lst2 = jp.QList(a=ex, separator=True, classes="col", dense=True)

        for ref in refs:
            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi)
            ql = jp.QItemLabel(a=qis)
            doinode = None
            if 'doi' in ref:
                doinode = G.fetch('[n:Document]', WHERE='n.data.doi = :doi', doi=ref['doi']).one

            if doinode is not None:
                lk = jp.Link(a=ql, href=f"/view/{doinode['uid']}", style="text-decoration:none;")
                jp.QIcon(a=lk, name="lens", color="positive", classes="q-mr-sm")
            else:
                jp.QIcon(a=ql, name="lens", color="grey-4", classes="q-mr-sm")
            formattedref = jp.Span(a=ql, inner_html=formatCrossrefRef(ref))

        #
        # Bibtext
        #
        ex = jp.QExpansionItem(a=lst, expand_separator=True, label=f"Bibtex")
        bib = bibtex.toBibEntry(item)
        jp.Pre(a=ex, text=bib, classes="q-pa-sm")

        #
        # Add to side-drawer
        #
        wp.actions_dialog = base.OokDialog(a=wp,
                                           button_label='Run',
                                           callback=doActions)
        cas = jp.QCardSection(a=wp.actions_dialog.content)
        wp.actions_group = jp.QOptionGroup(a=cas,
                        type="toggle",
                        options=[
                            {'label':'Reextract text', 'value':'extract'},
                            {'label':'Fetch meta', 'value':'fetch'},
                            {'label':'Relink people', 'value':'people'},
                            {'label':'Relink source', 'value':'source'},
                            {'label':'Set citekey', 'value':'citekey'},
                            ],
                        classes="full-width",
                        align="between")

        jp.QBtn(a=wp.drawer_list,
                label='Actions',
                icon='ion-play',
                flat=True,
                dialog=wp.actions_dialog,
                classes="full-width",
                align="between").on('click', base.openDialog)


        wp.attach_file_dialog = base.OokDialog(a=wp,
                                               title="Attach files",
                                               button_label='Attach',
                                               callback=attachFile)

        def file_input(self, msg):
            self.file_div.delete_components()
            print("-"*10, self, msg)
            for f in msg.files:
                print(f)
                jp.Div(a=self.file_div, text=f'{f.name} | {f.size} | {f.type} | {f.lastModified}', classes='')

        cas = jp.QCardSection(a=wp.attach_file_dialog.content)
        inf = jp.Input(a=cas, type="file", multiple=True, change=file_input)
        inf.file_div = jp.Div(a=cas)

        jp.QBtn(a=wp.drawer_list,
                label='Attach Files',
                icon='ion-attach',
                flat=True,
                dialog=wp.attach_file_dialog,
                classes="full-width",
                align="between").on('click', base.openDialog)

    elif kind=='Person':
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        name = ' '.join(item['given']) + ' ' + item['family']

        av=jp.QAvatar(a=row, square=True, size="md")
        jp.Img(a=av, src=f"/static/img/Person.svg")

        jp.Div(a=row, classes="text-h4 q-pa-sm", text=name, dense=True)
        wp.page_title.text=name
        wp.title=name

        # Collect documents by person
        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        docs = item.inN('e.kind = "Author"')
        row.add(createDocTable(docs))



    elif kind=='Group':
        wp.page_title.text=f"G:{item['name']}"
        wp.title=f"G:{item['name']}"
        wp.data['bgcolor']=item.get('bgcolor','')
        wp.data['fgcolor']=item.get('fgcolor','')

        # Title
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        av=jp.QAvatar(a=row, square=True, size="md")
        jp.Img(a=av, src=f"/static/img/Group.svg")
        jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"{item['name']}", dense=True)

        # Colors
        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")

        jp.Div(a=row, text="Colors", classes="text-h6 col-min")

        inbg=jp.QInputChange(a=row,
                       filled=True,
                       dense=True,
                       label="background",
                       classes="col-min q-px-sm",
                       model=[wp, 'bgcolor'],
                       rules="['anyColor']"
                       )
        ic=jp.QIcon(name="colorize", classes="cursor-pointer")
        pp=jp.QPopupProxy(a=ic, cover=True)
        jp.QColor(a=pp, model=[wp, 'bgcolor'])
        inbg.append_slot=ic

        infg=jp.QInputChange(a=row,
                       filled=True,
                       dense=True,
                       label="foreground",
                       classes="col-min q-px-sm",
                       model=[wp, 'fgcolor'],
                       rules="['anyColor']"
                       )
        infg.on('change', show)
        ic=jp.QIcon(name="colorize", classes="cursor-pointer")
        pp=jp.QPopupProxy(a=ic, cover=True)
        jp.QColor(a=pp, model=[wp, 'fgcolor'])
        infg.append_slot=ic

        # Documents
        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        docs = item.inN('e.kind = "In"')
        row.add(createDocTable(docs))

    elif kind=='Source':
        wp.page_title.text=f"S:{item['name']}"
        wp.title=f"S:{item['name']}"

        # Title
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        av=jp.QAvatar(a=row, square=True, size="md")
        jp.Img(a=av, src=f"/static/img/Source.svg")
        jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"{item['name']}", dense=True)

        # Documents
        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        docs = item.inN('e.kind = "From"')
        row.add(createDocTable(docs))

    elif kind=='File':

        # wp.head_html = "<script src='http://127.0.0.1:8000/static/lib/webviewer.min.js'></script>"
        # wp.head_html = '<script src="https://mozilla.github.io/pdf.js/build/pdf.js"></script>'


        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        parent = None
        tmp = item
        for i in range(10):
            # if it's more than 10 deep something is wrong!
            parent = tmp.inN().one
            if parent is None or parent['kind']=='Document':
                break
            tmp=parent

        if parent is None:
            jp.Div(a=row, classes="text-h4 q-pa-sm", text='Parent is None', dense=True)
        else:
            full_path = G.filepath(item)
            title = cleanTitle(parent.get('title','---'))
            wp.page_title.text=f"F:{title}"
            wp.title=f"F:{title}"

            #
            # Add to side-drawer
            #
            jp.QBtn(a=wp.drawer_list,
                text='Document',
                icon='description',
                href='/view/'+parent['uid'],
                type='a',
                flat=True,
                classes="full-width",
                align="between")

            #jp.Iframe(a=row, classes="col-12", style="height: 100vh;", src=f"/file/{item['uid']}")
            # jp.Iframe(a=row, classes="col-12", style="height: 100vh;",
            #           src=f"https://mozilla.github.io/pdf.js/web/viewer.html?File=http://localhost/file/{item['uid']}")

            #jp.Iframe(a=row, classes="col-12", style="height: 100vh;",
            #          src=f"https://mozilla.github.io/pdf.js/web/viewer.html?File=http://localhost/file/{item['uid']}")
            # jp.Div(a=row, id="viewer", classes="col", style="height: 100vh;")
            # wp.item = item

            # jp.Div(a=row, id="adobe-dc-view", classes="col", style="height: 95vh;")

            #jp.Div(a=row, classes="col", style="height: 100vh;", inner_html='<canvas id="the-canvas"></canvas>')

            # localhost 31f06deb7bdf42ddb058dfc36613230b
            # tardis.aalexei.github.beta.tailscale.net a090b57499074340b92453a7a29f1f6a

            keys = {
                'localhost':'31f06deb7bdf42ddb058dfc36613230b',
                'tardis.aalexei.github.beta.tailscale.net':'a090b57499074340b92453a7a29f1f6a',
            }

            u = urlparse(str(request.url))
            bits = u.netloc.split(':')
            host = bits[0].strip()
            port = ''
            key = ''
            if len(bits)==2:
                port = bits[1].strip()
            if host in keys:
                key = keys[host]

            wp.head_html = '''
            <script src="https://documentcloud.adobe.com/view-sdk/main.js"></script>
            '''
            '''
            <script type="text/javascript">
            const clientId = "%s";
            const urlToPDF = "/file/%s";
            const PDFfilename = "%s.pdf";

            const viewerOptions = {
                // embedMode: "FULL_WINDOW",
                defaultViewMode: "FIT_WIDTH",
                showDownloadPDF: false,
                showPrintPDF: false,
                showLeftHandPanel: true,
                showAnnotationTools: true
            };

            const saveOptions = {
                autoSaveFrequency: 0,
                enableFocusPolling: false,
                showSaveButton: true
            };

            function fetchPDF(urlToPDF) {
                return new Promise((resolve) => {
                    fetch(urlToPDF)
                        .then((resolve) => resolve.blob())
                        .then((blob) => {
                            resolve(blob.arrayBuffer());
                        })
                })
            };

            document.addEventListener("adobe_dc_view_sdk.ready", function () {
            //document.addEventListener("DOMContentLoaded", function () {
                // Create embedded view
                var adobeDCView = new AdobeDC.View({
                    clientId: clientId,
                    divId: "adobe-dc-view"
                });

                // Show the file
                var previewFilePromise = adobeDCView.previewFile(
                    {
                        content: { promise: fetchPDF(urlToPDF) },
                        metaData: { fileName: PDFfilename }
                    },
                    viewerOptions
                );

                adobeDCView.registerCallback(
                    AdobeDC.View.Enum.CallbackType.SAVE_API,

                    function (metaData, content, options) {
                        var uint8Array = new Uint8Array(content);
                        var blob = new Blob([uint8Array], { type: 'application/pdf' });
                        formData = new FormData();
                        //var pdfFilename = urlToPDF.split("/").slice(-1)[0];
                        //pdfFilename = pdfFilename.split(".")[0] + "-" + uuidv4() + ".pdf";
                        //formData.append('pdfFile', blob, pdfFilename);
                        formData.append('pdfFile', blob, PDFfilename);

                        //var zipFileName = pdfFilename.replace(".pdf", ".zip");

                        fetch("http://localhost:8888/editedpdf", {
                            method: 'POST',
                            body: formData,
                        })
                        /* .then(
                           function (response) {
                               if (response.status == 200) {
                                   console.log("Status 200")
                               }});*/

                        /* Save callback success case */
                        /*return new Promise((resolve, reject) => {
                            resolve({
                                code: AdobeDC.View.Enum.ApiResponseCode.SUCCESS,
                                data: {metaData: { fileName: PDFfilename }}
                            });
                        });*/

                        /* Save callback failure case */
                        return new Promise((resolve, reject) => {
                            reject({
                                code: AdobeDC.View.Enum.ApiResponseCode.FAIL,
                                data: {}
                            });
                        });

                    },

                    saveOptions
                );

            });
            //};
            //});
            </script>
            '''%(key,item['uid'],cleanTitle(parent.get('title','---')))

            wp.pdfview = Pdfembed(a=wp.content,
                                  style='height: 95vh; width: 100%;',
                                  classes='m-2 col',
                                  showDownloadPDF=False,
                                  showPrintPDF=False,
                                  showLeftHandPanel=True,
                                  showAnnotationTools=True,
                                  client_id=key,
                                  defaultViewMode = 'IN_LINE', #"FIT_WIDTH"
                                  pdf_url = f"http://localhost:9999/file/{item['uid']}",
                                  pdf_name = cleanTitle(parent.get('title','---')),
                                  )

            wp.on('page_ready', filePageReady)

    else:
        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        jp.Div(a=row, classes="text-h4 q-pa-sm col-12",
                text="Specialised view not implemented"
                )
        wp.page_title.text=''

    #
    # View table of all item data
    #
    wp.data_dialog = base.OokDialog(a=wp,
                                    full_width=True,
                                    full_height=True,
                                    )
    cas = jp.QCardSection(a=wp.data_dialog.content)

    columns = [{'name':'key', 'field':'key', 'label':'Key', 'align':'left'},
               {'name':'value', 'field':'value', 'label':'Value', 'align':'left'}]
    data = [{
        'key':k,
        'value':str(v),
    } for k,v in item.items()]
    jp.QTable(a=cas,
              title='Data for item:',
              row_key='key',
              classes='col-10',
              columns=columns,
              wrap_cells=True,
              dense=True,
              pagination={'rowsPerPage':10},
              data=data)

    # open data dialog
    jp.QBtn(a=wp.drawer_list,
            icon='ion-list',
            dialog=wp.data_dialog,
            flat=True,
            classes="full-width",
            label="Item data",
            align="between").on('click', base.openDialog)

    #
    # Bulk edit item data
    #
    wp.bulkedit_dialog = base.OokDialog(a=wp,
                                        full_width=True,
                                        full_height=True,
                                        persistent=True,
                                        callback=bulkeditSave,
                                        button_label='Save',
                                        title="Bulk Edit",
                                        )

    # error dialog for bulk edit
    wp.bulkedit_errordialog = base.OokDialog(a=wp.bulkedit_dialog,
                                             title="Error")
    cas = jp.QCardSection(a=wp.bulkedit_errordialog.content,
                          classes="q-pt-none")
    wp.bulkedit_errordialog.errorlist = jp.QList(a=cas)

    cas = jp.QCardSection(a=wp.bulkedit_dialog.content)
    wp.bulkedit_input = jp.QInput(a=cas,
              type="textarea",
              input_style="width:100%;height:80vh;resize: none;",
              input_class="items-stretch",
              outlined=True,
              )
    # btn.on('after', wp.afterNotify)
    # TODO fix notify

    # Open bulk edit dialog
    jp.QBtn(a=wp.drawer_list,
            icon='ion-create',
            flat=True,
            classes="full-width",
            label="Bulk Edit",
            align="between").on('click', bulkeditOpen)

    #
    # Delete
    #
    wp.delete_dialog = base.OokDialog(a=wp,
                                      callback=bulkeditSave,
                                      button_label='Delete',
                                      title="Confirm Delete",
                                      )



    # Open delete dialog
    del_btn = jp.QBtn(a=wp.drawer_list,
        label='Delete',
        icon='ion-trash',
        flat=True,
        classes="full-width",
        align="between").on('click', deleteOpen)

    # TMP
    # b=jp.QBtn(a=row,
    #           flat=True,
    #           label="Test",
    #           click=show,
    #           additional_properties=['button', 'metaKey','shiftKey','ctrlKey','altKey'],
    #           color="primary")


    # print(dir(jp.app))
    # print(dir(jp))
    # print(jp.app.state)
    # print(jp.app.host)


    return wp

#@jp.SetRoute('/editedpdf', methods=['POST'])
async def editedpdf(request):
    print('in editedpdf 1')
    if not base.loggedin(request):
        return jp.redirect('/login')

    print('in editedpdf 2')
    #form = await request.form()

    print('in editedpdf 3')
    # G = jp.app.state.G
    #print(request, form)

    return starlette.responses.Response(
        #content='',
        status_code = 200,
        #headers={'Content-Disposition':'attachment; filename="name.pdf"'},
        #media_type='application/pdf'
    )

@jp.SetRoute('/testpdf')
async def testdpdf(request):

    wp = base.OokPage(title="Ook Item", data={}, session_id=request.session_id)

    form = jp.Form(a=wp.content, action="/editedpdf", method="POST")
    submit_button = jp.Input( a=form, value='Submit Form', type='submit')

    return wp
