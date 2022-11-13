import justpy as jp
import json, string, re, logging
import asyncio
import unicodedata
import base64
from pydantic import ValidationError
from urllib.parse import urlsplit, urlparse
import starlette
from .cytoscape import Cytoscape
from . import base, graph
from ook_core.ook import (OokGraph, getAuthorList, formatReference,
                          stripNonAlnum, formatCrossrefRef, getAnnotatedMain,
                          linkOrCreateGroups, delinkGroups, updatePostEdit,
                          )

from ook_core import parsing, ook, bibtex
from .pdfembed import Pdfembed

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


class AnnotateDialog(base.OokDialog):
    def __init__(self, **kwargs):
        super().__init__(**base.defaults(
            kwargs,
            callback=self.setAnnotate,
            button_label='OK',
            title="Item Annotation",
            style="width: 700px; max-width: 80vw;",
            #persistent=True,
            item=None,
        ))

        sec = jp.QCardSection(a=self.content, style="width: 700px; max-width: 80vw;")
        div = jp.Div(a=sec, classes="text-h6 q-mb-sm")
        jp.Span(a=div, text="Copy to folder: ", classes="text-info q-pa-sm")
        self.annotate_folder_name = jp.Span(a=div)

        sec = jp.QCardSection(a=self.content)
        self.annotate_input = jp.QInput(a=sec, filled=True, value="", autofocus=True)
        self.annotate_input.on('keypress', self.annotateDialogChange)
        self.annotate_input.on('input', self.annotateDialogChange)
        # wp.annotate_input.on('change', annotateDialogChange)

        self.annotate_suggestions_div = jp.Div(a=sec)



    async def openDialog(self, msg):
        G = jp.app.state.G

        # Current folder
        self.displayFolder(self.item.get('annotate', ''))

        # Get list of all current annotation folders
        annots = G.fetch('[n:Document]', WHERE='n.data.annotate IS NOT NULL')
        folders = set()
        for an in annots:
            folders.add(an['annotate'])
        self.annotate_folders = folders

        self.displaySuggestions(folders)
        self.value = True

    async def annotateDialogChange(self, msg):
        '''
        Annotate dialog changed
        '''
        etype = msg.event_type
        suggestions = set(self.annotate_folders)
        if etype == 'keypress' and 'key_data' in msg and msg.key_data.key == 'Enter':
            # set annotate strip out non-alphanumeric
            value = sent = "".join(e for e in msg.value if e.isalnum())
            self.displayFolder(value)
            # clear input
            self.annotate_input.value=''

        elif etype == 'input':
            if msg.value!='':
                # update the suggestions table
                suggestions = set(f for f in self.annotate_folders if re.search(msg.value,f,re.I))
            else:
                # Full list of suggestions
                suggestions = set(self.annotate_folders)

        elif etype == 'update:selected':
            # add folder from suggested
            value = msg.value[0]['name']
            self.displayFolder(value)
            self.annotate_input.value=''

        self.displaySuggestions(suggestions)

    def displayFolder(self, name):
        self.annotate = name
        self.annotate_folder_name.text = name


    def displaySuggestions(self, suggestions):
        self.annotate_suggestions_div.delete_components()
        SuggestionsTable(a=self.annotate_suggestions_div,
                        suggestions=suggestions,
                        callback=self.annotateDialogChange)

    async def setAnnotate(self, msg):
        '''
        Set new annotate state
        '''
        annotate = self.annotate
        if annotate == '':
            annotate = None
        item = self.item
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


class GroupDialog(base.OokDialog):
    def __init__(self, **kwargs):
        super().__init__(**base.defaults(
            kwargs,
            callback=self.setGroups,
            button_label='OK',
            title="Item Groups",
            #persistent=True,
            item=None,
        ))

        sec = jp.QCardSection(a=self.content, style="width: 700px; max-width: 80vw;")
        jp.QItemLabel(a=sec, overline=True, text="Link item to groups:", classes="text-info q-pa-sm")
        self.groups_div = jp.Div(a=sec)

        sec = jp.QCardSection(a=self.content)
        jp.QItemLabel(a=sec, overline=True, text="Select or add (return):", classes="text-info q-pa-sm")
        self.group_input = jp.QInput(a=sec, filled=True, value="", autofocus=True)
        self.group_input.on('keypress', self.groupDialogChange)
        self.group_input.on('input', self.groupDialogChange)

        self.group_suggestions_div = jp.Div(a=sec)
        self.groupnames = set()
        self.allgroupnames = set()

    async def openDialog(self, msg):
        G = jp.app.state.G
        groups = self.item.outN('n.kind = "Group"')
        self.groupnames=set(n['name'] for n in groups)
        allgroups = G.fetch('(n:Group)')
        self.allgroupnames = set(n['name'] for n in allgroups)

        print(self.item)
        print(self.groupnames)
        print(self.allgroupnames)

        self.displayGroups(self.groupnames)
        self.displaySuggestions(self.allgroupnames-self.groupnames)
        self.value = True

    def displayGroups(self, groups):
        self.groups_div.delete_components()
        for g in groups:
            jp.QChip(a=self.groups_div,
                     label=g,
                     removable=True,
                     ).on('remove', self.groupDialogChange)

    def displaySuggestions(self, suggestions):
        self.group_suggestions_div.delete_components()
        SuggestionsTable(a=self.group_suggestions_div,
                        suggestions=suggestions,
                        callback=self.groupDialogChange)

    async def groupDialogChange(self, msg):
        '''
        Changes in the group editing dialog
        '''
        etype = msg.event_type

        suggestions = self.allgroupnames-self.groupnames

        #if etype == 'change':
        if etype == 'keypress' and 'key_data' in msg and msg.key_data.key == 'Enter':
            value = msg.value
            # Add a new group
            if value not in self.groupnames:
                self.groupnames.add(value)
                if value in suggestions:
                    suggestions.remove(value)
            # clear input
            self.group_input.value=''

        elif etype == 'input':
            if msg.value!='':
                # update the suggestions table
                suggestions = set(g for g in suggestions if re.search(msg.value,g,re.I))
        elif etype == 'remove':
            # remove one of the groups
            value = msg.target.label

            if value in self.groupnames:
                self.groupnames.remove(value)
                suggestions.add(value)

        elif etype == 'update:selected':
            # add group from suggested
            value = msg.value[0]['name']

            if value not in self.groupnames:
                self.groupnames.add(value)
                if value in suggestions:
                    suggestions.remove(value)

            # clear input
            self.group_input.value=''

        # update the UI elements
        self.displayGroups(self.groupnames)
        self.displaySuggestions(suggestions)


    async def setGroups(self, msg):
        '''
        Set the new groups
        '''
        new_group_names = self.groupnames
        item = self.item
        current_groups = item.outN('n.kind = "Group"')
        current_group_names = set([g['name'] for g in current_groups])
        groups_to_add = new_group_names-current_group_names
        groups_to_remove = current_group_names-new_group_names

        ook.linkOrCreateGroups(item, groups_to_add)
        ook.delinkGroups(item, groups_to_remove)
        ook.updatePostEdit(item)

        logging.info(f'Added groups:{groups_to_add}, Remobed groups:{groups_to_remove}')
        self.value = False
        await msg.page.reload()
        # await msg.page.update()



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


def stripAccents(s):
   return ''.join(c for c in unicodedata.normalize('NFD', s)
                  if unicodedata.category(c) != 'Mn')

class CitesDialog(base.OokDialog):
    '''
    Dialog to add and modify citations from document
    '''
    def __init__(self, a, item):
        super().__init__(
            a=a,
            transition_show='scale',
            transition_hide='scale',
            title="Set Cites",
            full_width=True,
            full_height=True,
            persistent=True,
        )
        self.item=item

        cas = jp.QCardSection(a=self.content)
        self.cites_input = jp.QInput(a=cas,
                                     type="textarea",
                                     input_style="width:100%;height:80vh;resize: none;",
                                     input_class="items-stretch",
                                     outlined=True,
                                     autofocus=True,
              )

        self.versions = [self.item.get('citations','')]
        self.cites_input.value=self.versions[0]
        self.current_version = 0

        # override actions
        self.actions.delete_components()
        self.undobtn = jp.QBtn(a=self.actions,
                round=True,
                icon="undo",
                disable=True,
                click=self.undo,
                )
        self.redobtn = jp.QBtn(a=self.actions,
                round=True,
                icon="redo",
                disable=True,
                click=self.redo
                )

        jp.QBtn(a=self.actions,
                flat=True,
                label="Cancel",
                v_close_popup=True,
                classes="bg-secondary text-info")
        jp.QBtn(a=self.actions,
                flat=True,
                label="Clean",
                v_close_popup=False,
                classes="bg-dark text-info",
                click=self.clean)
        jp.QBtn(a=self.actions,
                label="Set Cites",
                classes="bg-dark text-info",
                click=self.setCites)

    async def setCites(self, msg):
        print('setCites')
        self.item['citations'] = self.cites_input.value
        self.item.save()
        ook.relinkCitations(self.item)
        self.value=False

    def undo(self, msg):
        self.current_version = max(0, self.current_version-1)
        self.cites_input.value = self.versions[self.current_version]
        self.setVersionBtns()

    def redo(self, msg):
        self.current_version = min(len(self.versions)-1, self.current_version+1)
        self.cites_input.value = self.versions[self.current_version]
        self.setVersionBtns()

    def pushUndo(self, text):
        if len(self.versions)>self.current_version+1:
            del self.versions[self.current_version+1:]
        self.versions.append(text)
        self.current_version +=1
        self.setVersionBtns()

    def setVersionBtns(self):
        if self.current_version > 0:
            self.undobtn.disable = False
        else:
            self.undobtn.disable = True

        if self.current_version < len(self.versions)-1:
            self.redobtn.disable = False
        else:
            self.redobtn.disable = True


    async def clean(self, msg):
        '''
        Clean up citation text, mainly:
        - expand out numeric ranges
        - guess citation keys
        - remove extra spaces
        '''

        raw = self.cites_input.value

        # Keep copy for undo
        if self.versions[self.current_version]!=raw:
            self.pushUndo(raw)

        clean = ook.cleanCitations(raw)
        self.cites_input.value = clean

        # Keep copy for undo
        if self.versions[self.current_version]!=clean:
            self.pushUndo(clean)


    async def openDialog(self, msg):
        self.value=True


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

def augmentContext(contexts, currentkey, g):
    '''
    Resolve citations. contexts is a list of citation contexts.
    Citations are marked as ==citekey
    '''

    # N.B. Justpy's parse_html() can't cope with multiple top-level text sequences
    # so wrap everything in <spans>'s

    htmlcontexts = []
    for text in contexts:
        text = re.sub('=='+currentkey, f'</span><q-badge label="{currentkey}" color="yellow"><span>', text)
        for i,ref in enumerate(re.findall('==\w+', text)):
            node = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=ref[2:]).one
            if node is not None:
                text = re.sub(ref, f'</span><a style="text-decoration:none;" href="/view/{node["uid"]}"><q-badge outline label="{node["citekey"]}" color="green"/><q-tooltip>{node["title"]}</q-tooltip></a><span>', text)
            else:
                text = re.sub(ref, f'</span><a style="text-decoration:none;" href="/api?cmd=view&citekey={ref[2:]}"><q-badge outline label="{ref[2:]}" color="red"/></a><span>', text)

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

#
# File Handling
#

async def filePageReady(self, msg):
    pdfview = msg.page.pdfview
    await pdfview.run_method(f'''
    renderPdf("{pdfview.pdf_url}", "{pdfview.pdf_name}");
    ''', msg.websocket)

async def fileSave(self, msg):
    logging.info("Saving annotations to file '%s'", msg.file_name)
    uid = msg.page.pdfview.pdf_uid

    G = jp.app.state.G
    fnode = G.getuid(uid)

    # If the node doesn't exist in the DB, give error but continue
    if fnode is None:
        logging.error(f"UID of annotated file {fnode} not in DB!")
        return

    if fnode['kind'] != 'File':
        logging.error(f"annotated uid {fnode} is not of kind 'File'.")
        return

    # Check node is an annotated file
    ine = fnode.inE('e.kind = "Annotated"')
    if len(ine)==0:
        # this is not an annotated file
        outN = fnode.outN('e.kind = "Annotated"').one
        if outN is not None:
            # go to annotated file
            logging.debug("Adjusting to child annotated file")
            fnode = outN
        else:
            # create new annotated file
            logging.info("Creating new child annotated file")

            fpath = G.filepath(fnode)
            # first copy filenode under new uid
            out = ook.addFile(G, fpath, allow_duplicates=True)
            if out['status'] == 'error':
                logging.warning("Unable to add annotation copy, error %s", out['error'])
                return

            anode = out['node']
            G.Edge(fnode,'Annotated',anode).save()

            # now treat new file as the target
            fnode = anode

    else:
        logging.info(f'Saving annotations into node {fnode}')

    fpath = G.filepath(fnode)

    # fp = open(f'/tmp/{msg.page.pdfview.pdf_uid}.pdf','wb')
    fp = fpath.open('wb')
    content = base64.b64decode(msg.file_content)
    fp.write(content)
    fp.close()
    # print(f'Wrote: /tmp/m_{msg.page.pdfview.pdf_uid}')

    ook.addFileStats(fnode, fpath)
    fnode.save()
    ook.updatePostEdit(fnode)
    # logging.info("Importing: %s", apath.name)


# PDFJS:
# PDFfilename =
# initialDoc: 'http://localhost:8000/file/%s',
# cmd = """
# WebViewer({
#     path: 'http://localhost:8000/static/lib',
#     licenseKey: 'dcDVG45jqfuisi3N2mHF',
#     initialDoc: 'http://localhost:8000/file/%s',
# }, document.getElementById('viewer')).then(instance => {
#     const { documentViewer } = instance;
#     });
# """%wp.item['uid']
#     cmd = """
#     pdfjsLib.GlobalWorkerOptions.workerSrc =
#   "https://mozilla.github.io/pdf.js/build/pdf.worker.min.js";
# pdfjsLib.getDocument('http://localhost:8000/file/%s').promise.then(doc => {
#   console.log(`This document has ${doc._pdfInfo.numPages} pages.");
# });
#     """%wp.item['uid']

#@jp.SetRoute('/file/{uid}')
async def servePdf(request):
    base.setSessionId(request)
    if not base.loggedin(request):
       return jp.redirect('/login')

    G = jp.app.state.G
    uid = request.path_params.get('uid')

    item=G.getuid(uid)
    full_path = G.filepath(item)

    doc = ook.getDocumentParent(item)
    name = 'Document.pdf'
    if doc is not None:
        name = doc.get('citekey', 'Document.pdf')
    # with full_path.open('rb') as fp:
    #     data = fp.read()

    # TODO allow for serving non-pdf files
    # return starlette.responses.Response(
    #     content=data,
    #     #headers={'Content-Disposition':'attachment; filename="name.pdf"'},
    #     media_type='application/pdf'
    # )
    return starlette.responses.FileResponse(
        #content=data,
        path=full_path,
        headers={'Content-Disposition':'filename="%s"'%name},
        media_type='application/pdf'
    )

jp.app.routes.insert(0, starlette.routing.Route('/file/{uid}', endpoint=servePdf))

async def copyCitekey(self, msg):
    #await msg.page.run_javascript(f'navigator.clipboard.writeText("{msg.target.href}")')
    # command = '''
    # await navigator.clipboard
    #   .writeText("%s")
    #   .then(() => {
    #     alert("successfully copied");
    #   })
    #   .catch(() => {
    #     alert("something went wrong");
    #   });
    # '''%msg.target.href
    # command = '''
    # await navigator.clipboard.writeText("%s")
    # '''%msg.target.href
    command='''
    navigator.clipboard.writeText("%(citekey)s").then(function() {
    /* clipboard successfully set */
    }, function() {
    /* clipboard write failed */
    alert("Couldn't copy citekey: %(citekey)s");
    });
    '''%{'citekey':msg.target.citekey}
    await msg.page.run_javascript(command)
    msg.page.notify('Link Copied', icon='ion-copy')



async def groupPosChanged(self, msg):
    wp = msg.page
    target = msg.target_id
    print('Command to run on',[target],f'getElementById("{target}").position()')
    print(msg)
    pos = await wp.group_body.cyto.run_method_get_output(f'getElementById("{target}").position()', msg.websocket)
    print(f'Node "{target}" moved to {pos}')
    e = wp.group_body.node_to_edge[target]
    ui = e.get('ui',{})
    ui['pos'] = [pos['x'],pos['y']]
    e['ui'] = ui
    e.save()
    print(e.data)

async def handle_page_event(self, msg):
    print(msg)
    wp = msg.page
    await wp.group_body.cyto.handle_page_event(msg)


class GroupBody(jp.Div):
    def __init__(self, **kwargs):
        super().__init__(**base.defaults(
            kwargs,
            group = None,
            #wp = None,
        ))

    def updateBody(self, wp):

        mode = wp.data['tab']
        self.delete_components()
        #wp = self.wp

        if mode=='list':
            docs = self.group.inN('e.kind = "In"')
            base.NodeList(a=self, nodes=docs, kind="Document", title="Papers in group:")


        elif mode=='graph':
            # wp.head_html = '''
            # <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.21.1/cytoscape.min.js"></script>
            # <script src="/static/js/cytoscape-cxtmenu.js"></script>
            # <script src="/static/js/cytoscape-compound-drag-and-drop.js"></script>
            # '''
            # node_graph = jp.Div(a=self, classes="row fit items-start q-px-sm")
            layout = {'name': 'preset'}

            edges = self.group.inE('e.kind = "In"')
            nodedata = []

            cols = 6
            width = 70
            height = 40
            i = 0
            node_to_edge = {}
            for e in edges:
                if 'ui' in e and 'pos' in e['ui']:
                    x,y = e['ui']['pos']
                else:
                    x = width*(i%cols)
                    y = height*int(i/cols)
                    i += 1
                n = e.start
                node_to_edge[n['uid']] = e
                ndata = {
                    'id':n['uid'],
                    'kind':n['kind'],
                    'label': graph.defaultNodeLabel(n),
                }

                nodedata.append({'data':ndata, 'position':{'x':x,'y':y}})

            elements = {"nodes":nodedata}

            self.cyto = Cytoscape(a=self,
                                style = 'float:left; left:0; top:0; width: 100%; height: 80vh;',
                                classes='bg-primary',
                                elements = elements,
                                graphstyle = graph.graph_stylesheet,
                                layout = layout,
                                minZoom = 0.01,
                                maxZoom = 200,
                                allowed_events = ['ctxmenu','free','tap'],
                                plugins = [graph.ctxmenuconfig],
                                )
            self.node_to_edge = node_to_edge
            self.cyto.on('free', groupPosChanged)
            #wp.on('result_ready', self.cyto.handle_page_event)
            # wp.on('result_ready', handle_page_event)

        else:

            wp.data['bgcolor']=self.group.get('bgcolor','')
            wp.data['fgcolor']=self.group.get('fgcolor','')
            jp.Div(a=self, text="Colors", classes="text-h6 col-min")

            inbg=jp.QInputChange(a=self,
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

            infg=jp.QInputChange(a=self,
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


#
# /view/
#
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
        row = jp.Div(a=wp.content, classes="row fit items-center")
        #av=jp.QAvatar(a=row, square=True, size="md")
        #jp.Img(a=av, src=f"/static/img/{item['var_file']['icon']}")
        jp.Div(a=row, classes="text-h5 text-positive", text=title, dense=True)
        wp.page_title.text=f"{item.get('citekey','')} {title}"
        wp.title=cleanTitle(title)

        #
        # Authors
        #
        row = jp.Div(a=wp.content, classes="row fit items-start")
        for author in getAuthorList(item):
            base.PersonSpan(a=row, node=author, classes="q-pa-none q-mr-sm text-h6")

        #
        # Citekey and ref
        #
        row = jp.Div(a=wp.content, classes="row fit items-center")
        fref = formatReference(item)
        ref = f"<i>{fref['name']}</i>, {fref['ref']}"
        jp.Div(a=row, classes="col-min", inner_html=ref)

        if 'citekey' in item:
            #THEME
            chip=jp.QChip(a=row,
                          #color="gray",
                          square=True,
                          classes="col-min text-body2",
                          )
            av = jp.QAvatar(a=chip)
            jp.QBtn(a=av,
                    icon="content_copy",
                    href=f"ook:{item['citekey']}",
                    inner_html=base.copyDiv('ook:'+item["citekey"]),
                    flat=True,
                    dense=True)
            jp.Span(a=chip, text=f"ook:{item['citekey']}")

        if 'doi' in item:
            chip = jp.QChip(a=row, square=True)
            #THEME
            jp.QAvatar(a=chip, text="doi", color="black", style="color:white;")
            jp.Link(a=chip,
                    href=f"https://doi.org/{item['doi']}",
                    text=item['doi'],
                    style="text-decoration:none;",
                    classes="col-min text-body2",
                    #color="gray",
                    )
        elif 'url' in item:
            chip = jp.QChip(a=row, square=True)
            #THEME
            jp.QAvatar(a=chip, text="url", color="black", style="color:white;")
            jp.Link(a=chip,
                    href=f"{item['url']}",
                    text=item['url'],
                    style="text-decoration:none;",
                    classes="col-min text-body2",
                    #color="gray",
                    )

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
                         color="negative")
        rat.item = item
        rat.on('input', base.ratingChange)

        #
        # Annotation
        #
        ad=AnnotateDialog(a=wp, item=item)

        if 'annotate' in item:
            aname = item['annotate']
        else:
            aname = None
        jp.QBtn(a=row,
                label=aname,
                icon_right="ion-create",
                classes="q-mx-sm text-caption",
                no_caps=True,
                color="secondary",
                ).on('click', ad.openDialog)


        #
        # Groups
        #
        wp.group_dialog = GroupDialog(a=wp, item=item)
        jp.QBtn(a=row,
                icon="ion-pricetag",
                padding="xs",
                classes="q-mx-sm text-caption",
                color="secondary",
                ).on('click', wp.group_dialog.openDialog)

        groups = item.outN('n.kind = "Group"')
        for g in groups:
            base.GroupChip(a=row, node=g)


        #
        # Abstract
        #
        row = jp.Div(a=wp.content, classes="row fit justify-center q-px-sm")
        ab=jp.Div(a=row,
            classes="text-body1 q-pa-sm col-11 text-justify",
            text=item.get('abstract',''),
            )

        #
        # Files
        #
        # First collect nodes of attached files
        row = jp.Div(a=wp.content, classes="row fit justify-center q-px-sm")
        files = []
        for f in item.outN('n.kind=="File"', ORDER='e.data.order'):
            uid = f['uid']
            mime = f['mime_type']
            pages = f.get('pages','?')
            role = f.get('role', None)
            allannotated = f.outN('e.kind=="Annotated"')
            annotated = allannotated.one
            if len(allannotated)>1:
                logging.warning('File %s has multiple annotated files attached', f['uid'])

            c = jp.QCard(a=row, classes="q-ma-sm")
            csh = jp.QCardSection(a=c, horizontal=True)
            csv = jp.QCardSection(a=csh, vertical=True, classes="bg-negative text-info")
            cs = jp.QCardSection(a=csv, horizontal=True, classes="items-center")
            lnk = jp.Link(a=cs, href=f"/file/{uid}", type="a")
            jp.QIcon(a=lnk, name="ion-document", size="md")
            jp.Div(a=cs, text=mime)
            cs = jp.QCardSection(a=csv, classes="q-pa-xs text-center")
            roletext = ''
            if role is not None:
                roletext = f['role']
            jp.Div(a=cs, text=f"{roletext} ({pages} pgs)")
            cs = jp.QCardActions(a=csh, vertical=True, classes="justify-around vertical-top q-px-sm")
            if annotated is not None:
                jp.QBtn(a=cs, type="a", href=f"/view/{annotated['uid']}", icon="visibility", flat=True)
                jp.QBtn(a=cs, type="a", href=f"/file/{annotated['uid']}", icon="file_download", flat=True)
            else:
                jp.QBtn(a=cs, type="a", href=f"/view/{uid}", icon="visibility", flat=True)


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

            citekey = nn.get('citekey', '')
            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi)
            lbl = jp.QItemLabel(a=qis, header=True)
            jp.Link(a=lbl, href=f'/api?cmd=view&citekey={citekey}', text=citekey)

            contexts = e.get('context',[])
            contexts = augmentContext(contexts, item.get('citekey','unknowncitekey'), G)
            for context in contexts:
                qi = jp.QItem(a=lst2)
                qis = jp.QItemSection(a=qi, avatar=True, top=True)
                jp.QIcon(a=qis, name="comment")
                qis = jp.QItemSection(a=qi)#, classes="q-pl-md")
                jp.parse_html(context, a=qis)

        #
        # Outgoing citations
        #
        outcitations = set()
        for e in item.outE('e.kind = "Cite"'):
            if 'context' in e:
                contexts = e.get('context',[])
                contexts = augmentContext(contexts, item.get('citekey','unknowncitekey'), G)
                for txt in contexts:
                    outcitations.add(txt)
        ex = jp.QExpansionItem(a=lst, expand_separator=True, label=f"{len(outcitations)} Citations Out")
        lst2 = jp.QList(a=ex, separator=True, classes="col")
        for c in outcitations:
            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi, avatar=True, top=True)
            jp.QIcon(a=qis, name="comment")
            qis = jp.QItemSection(a=qi, classes="q-pl-md")
            p=jp.parse_html(c, a=qis)

        #
        # References
        #
        refs  = item.get('references',[])
        ex = jp.QExpansionItem(a=lst, expand_separator=True, label=f"{len(refs)} References")
        lst2 = jp.QList(a=ex, separator=True, classes="col", dense=True)

        for ref in refs:
            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi, classes="q-pl-md")
            ql = jp.QItemLabel(a=qis)
            doinode = None
            if 'doi' in ref:
                doinode = G.fetch('[n:Document]', WHERE='n.data.doi = :doi', doi=ref['doi']).one

            if doinode is not None:
                lk = jp.Link(a=ql, href=f"/view/{doinode['uid']}", style="text-decoration:none;")
                #THEME
                jp.QIcon(a=lk, name="lens", color="green", classes="q-mr-sm")
            else:
                #THEME
                jp.QIcon(a=ql, name="lens", color="red", classes="q-mr-sm")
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
                                           title="Actions",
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
                type='a',
                dialog=wp.actions_dialog,
                classes="full-width",
                align="between").on('click', base.openDialog)


        wp.attach_file_dialog = base.OokFileAttachDialog(a=wp,
                                                   title="Attach files",
                                                   button_label='Attach',
                                                   )

        jp.QBtn(a=wp.drawer_list,
                label='Attach Files',
                icon='ion-attach',
                flat=True,
                type='a',
                dialog=wp.attach_file_dialog,
                classes="full-width",
                align="between").on('click', base.openDialog)

        #
        # Cites dialog
        #
        wp.cites_dialog = CitesDialog(a=wp, item=item)
        jp.QBtn(a=wp.drawer_list,
                label='Edit Cites',
                icon='ion-git-compare',
                flat=True,
                type='a',
                dialog=wp.cites_dialog,
                classes="full-width",
                align="between",
                click=wp.cites_dialog.openDialog,
                )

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
        base.NodeList(a=row, nodes=docs, kind="Document", title="Papers")
        #row.add(createDocTable(docs))



    elif kind=='Missing':
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")

        av=jp.QAvatar(a=row, square=True, size="lg")
        jp.Img(a=av, src=f"/static/img/{ook.getIcon(item)}")

        name = item.get('citekey','*no citekey*')
        jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"Missing: {name}")
        wp.page_title.text=name
        wp.title=name

        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        jp.Div(a=row, classes="text-h6 q-pa-sm col-12", text=f"Reference:")
        jp.Div(a=row, classes="q-pa-sm col-12", text=item.get('reference','*no reference*'))

        #
        # Incomming citations
        #
        incites = item.inE('e.kind = "Cite"')

        jp.Div(a=row, classes="text-h6 q-pa-sm col-12", text=f"Citations:")
        lst2 = jp.QList(a=row, bordered=True, classes="col-12")
        for i,e in enumerate(incites):
            nn = e.start

            citekey = nn.get('citekey', '')
            qi = jp.QItem(a=lst2)
            qis = jp.QItemSection(a=qi)
            lbl = jp.QItemLabel(a=qis, header=True)
            jp.Link(a=lbl, href=f'/api?cmd=view&citekey={citekey}', text=citekey)

            contexts = e.get('context',[])
            contexts = augmentContext(contexts, item.get('citekey','unknowncitekey'), G)
            for context in contexts:
                qi = jp.QItem(a=lst2)
                qis = jp.QItemSection(a=qi, avatar=True, top=True)
                jp.QIcon(a=qis, name="comment")
                qis = jp.QItemSection(a=qi)
                jp.parse_html(context, a=qis)


    elif kind=='Group':
        wp.page_title.text=f"G:{item['name']}"
        wp.title=f"G:{item['name']}"
        wp.data['tab']='group'

        # jp.QBtn(a=wp.drawer_list,
        #         label='Attach Files',
        #         icon='ion-attach',
        #         flat=True,
        #         type='a',
        #         dialog=wp.attach_file_dialog,
        #         classes="full-width",
        #         align="between").on('click', base.openDialog)

        async def switchTabs(self, msg):
            #print('switchTabs:', msg.page.data['tab'])
            msg.page.group_body.updateBody(msg.page)
            # if msg.page.data['tab'] == 'list':
            #     msg.page.node_list.show = True
            #     msg.page.node_graph.show = False
            #     msg.page.node_edit.show = False
            # elif msg.page.data['tab'] == 'graph':
            #     msg.page.node_list.show = False
            #     msg.page.node_graph.show = True
            #     msg.page.node_edit.show = False
            # else:
            #     msg.page.node_list.show = False
            #     msg.page.node_graph.show = False
            #     msg.page.node_edit.show = True

        jp.QBtnToggle(a=wp.post_list,
                      options=[
                          {'label':'List', 'value':'list'},
                          {'label':'Graph', 'value':'graph'},
                          {'label':'Edit', 'value':'edit'},
                      ],
                      filled = True,
                      spread = True,
                      model = [wp, 'tab'],
                      value = 'list',
                      classes = "q-ma-sm text-info",
                      align="between").on('input', switchTabs)

        wp.head_html = '''
        <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.21.1/cytoscape.min.js"></script>
        <script src="/static/js/cytoscape-cxtmenu.js"></script>
        '''
        # <script src="/static/js/cytoscape-compound-drag-and-drop.js"></script>

        #
        # Title and description
        #
        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        av=jp.QAvatar(a=row, square=True, size="md")
        jp.Img(a=av, src=f"/static/img/Group.svg")
        jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"{item['name']}", dense=True)
        jp.Div(a=row, classes="text-body2 q-pa-sm", text=f"{item.get('description','')}", dense=True)

        # row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        wp.group_body = GroupBody(a=wp.content, group=item, classes="row fit items-start q-px-sm")
        wp.group_body.updateBody(wp)

        wp.on('result_ready', handle_page_event)
        # wp.on('result_ready', wp.cyto.handle_page_event)
        #wp.on('result_ready', wp.cyto.handle_page_event)
        #
        # Edit
        #
        # wp.node_edit = jp.Div(a=row, show=False)

        # jp.Div(a=wp.node_edit, text="Colors", classes="text-h6 col-min")

        # inbg=jp.QInputChange(a=wp.node_edit,
        #                filled=True,
        #                dense=True,
        #                label="background",
        #                classes="col-min q-px-sm",
        #                model=[wp, 'bgcolor'],
        #                rules="['anyColor']"
        #                )
        # ic=jp.QIcon(name="colorize", classes="cursor-pointer")
        # pp=jp.QPopupProxy(a=ic, cover=True)
        # jp.QColor(a=pp, model=[wp, 'bgcolor'])
        # inbg.append_slot=ic

        # infg=jp.QInputChange(a=wp.node_edit,
        #                filled=True,
        #                dense=True,
        #                label="foreground",
        #                classes="col-min q-px-sm",
        #                model=[wp, 'fgcolor'],
        #                rules="['anyColor']"
        #                )
        # infg.on('change', show)
        # ic=jp.QIcon(name="colorize", classes="cursor-pointer")
        # pp=jp.QPopupProxy(a=ic, cover=True)
        # jp.QColor(a=pp, model=[wp, 'fgcolor'])
        # infg.append_slot=ic


        # #
        # # List
        # #
        # wp.node_list = jp.Div(a=row)
        # docs = item.inN('e.kind = "In"')
        # base.NodeList(a=wp.node_list, nodes=docs, kind="Document", title="Papers in group:")


        # #
        # # Graph
        # #
        # wp.node_graph = jp.Div(a=wp.content, classes="row fit items-start q-px-sm", show=False)
        # wp.head_html = '''
        # <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.21.1/cytoscape.min.js"></script>
        # <script src="/static/js/cytoscape-cxtmenu.js"></script>
        # <script src="/static/js/cytoscape-compound-drag-and-drop.js"></script>
        # '''

        # layout = {'name': 'preset'}

        # edges = item.inE('e.kind = "In"')
        # nodedata = []

        # cols = 6
        # width = 70
        # height = 40
        # i = 0
        # node_to_edge = {}
        # for e in edges:
        #     if 'ui' in e and 'pos' in e['ui']:
        #         x,y = e['ui']['pos']
        #     else:
        #         x = width*(i%cols)
        #         y = height*int(i/cols)
        #         i += 1
        #     n = e.start
        #     node_to_edge[n['uid']] = e
        #     ndata = {
        #         'id':n['uid'],
        #         'kind':n['kind'],
        #         'label': graph.defaultNodeLabel(n),
        #     }

        #     nodedata.append({'data':ndata, 'position':{'x':x,'y':y}})

        # elements = {"nodes":nodedata}

        # wp.cyto = Cytoscape(a=wp.node_graph,
        #                     style = 'float:left; left:0; top:0; width: 100%; height: 80vh;',
        #                     classes='bg-primary',
        #                     elements = elements,
        #                     graphstyle = graph.graph_stylesheet,
        #                     layout = layout,
        #                     minZoom = 0.01,
        #                     maxZoom = 200,
        #                     allowed_events = ['ctxmenu','free','tap'],
        #                     plugins = [graph.ctxmenuconfig, "cyto.compoundDragAndDrop({});"],
        #                     )
        # wp.cyto.node_to_edge = node_to_edge
        # wp.cyto.on('free', groupPosChanged)
        # wp.on('result_ready', wp.cyto.handle_page_event)

        # # tp = jp.QTabPanel(a=tabs, name='graph')
        # # jp.Div(a=tp, text="Other")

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
        base.NodeList(a=row, nodes=docs, kind="Document", title="Papers")
        #row.add(createDocTable(docs))

    elif kind=='File':

        # wp.head_html = '<script src="https://mozilla.github.io/pdf.js/build/pdf.js"></script>'

        row = jp.Div(a=wp.content, classes="row fit items-start q-px-sm")
        parent = ook.getDocumentParent(item)

        if parent is None:
            jp.Div(a=row, classes="text-h4 q-pa-sm", text='Parent is None', dense=True)
        else:
            full_path = G.filepath(item)
            title = cleanTitle(parent.get('title','---'))
            wp.page_title.text=f"F:{parent.get('citekey','')} {title}"
            wp.title=f"F:{title}"

            #
            # Add to side-drawer
            #
            jp.QBtn(a=wp.drawer_list,
                label='Document',
                icon='description',
                href='/view/'+parent['uid'],
                type='a',
                flat=True,
                classes="full-width",
                align="between")

            b=jp.QBtn(a=wp.drawer_list,
                      label=f"Copy citekey",
                      icon="content_copy",
                      citekey=f"ook:{parent.get('citekey','???')}",
                      click=copyCitekey,
                      after=wp.afterNotify,
                      #type='a',
                      # onclick=f'navigator.clipboard.writeText("ook:{item["citekey"]}")',
                      flat=True,
                      classes="full-width",
                      #inner_html=base.copyDiv('ook:'+parent['citekey']),
                      align="between")

            u = urlparse(str(request.url))
            bits = u.netloc.split(':')
            host = bits[0].strip()
            port = ''
            key = ''
            if len(bits)==2:
                port = bits[1].strip()
            # grab Adobe key for domain
            key = jp.config(host, default='')


            wp.head_html = '''
            <script src="https://documentcloud.adobe.com/view-sdk/viewer.js"></script>
            '''
            # <script src="/static/components/justpy-pdfembed/justpy-pdfembed/components/pdfembed.js"></script>


            # Strip out just the path and add new path to pdf
            url = f"{request.url.scheme}://{request.url.hostname}:{request.url.port}/file/{item['uid']}"
            # url = f"https://refs.entropy.energy/file/{item['uid']}"
            # key = jp.config('refs.entropy.energy')

            # Get username for PDF annotations
            session = jp.app.state.sessions.setdefault(request.session_id, {})
            username = session['name']

            wp.pdfview = Pdfembed(a=wp.content,
                                  style='height: 95vh; width: 100%;',
                                  classes='m-2 col',
                                  showDownloadPDF=False,
                                  showPrintPDF=False,
                                  showLeftHandPanel=True,
                                  showAnnotationTools=True,
                                  client_id=key,
                                  pdf_url = url,
                                  pdf_name = cleanTitle(parent.get('title','---')),
                                  pdf_uid = item['uid'],
                                  username = username,
                                  )

            wp.on('page_ready', filePageReady)
            wp.pdfview.on('file_save', fileSave)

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
            type='a',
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
                                  autofocus=True,
                                  )
    # btn.on('after', wp.afterNotify)
    # TODO fix notify

    # Open bulk edit dialog
    jp.QBtn(a=wp.drawer_list,
            icon='ion-create',
            flat=True,
            type='a',
            classes="full-width",
            label="Bulk Edit",
            align="between").on('click', bulkeditOpen)

    jp.QBtn(a=wp.drawer_list,
            icon='ion-git-network',
            flat=True,
            type='a',
            classes="full-width",
            label="Neibourhood",
            href=f"/graph/nn/{item['uid']}",
            align="between")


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
        type='a',
        classes="full-width",
        align="between").on('click', deleteOpen)

    return wp

