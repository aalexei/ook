// Space view: cytoscape graph of the items in a space.
// Configuration comes from the JSON block #space-config rendered by the server.
const config = JSON.parse(document.getElementById('space-config').textContent);
const spaceUrl = `/x/space/${config.spaceuid}`;

//
// Server communication
//
async function postJSON(url, data) {
    const response = await fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data),
    });
    if (response.redirected && new URL(response.url).pathname === '/login') {
        // Session expired: go and log in again
        window.location.href = response.url;
    } else if (!response.ok) {
        console.error(`POST ${url} failed: ${response.status}`);
    }
    return response;
}

// Dialogs: content from url is loaded into #space_modal inside the page's main_modal.
// Shown once htmx has settled the content: the htmx.ajax promise resolves before the
// new form is wired up, and a quick click would then submit it as a plain form.
function openSpaceModal(url) {
    const target = document.getElementById('space_modal');
    target.addEventListener('htmx:afterSettle', () => main_modal.showModal(), {once: true});
    return htmx.ajax('GET', url, target);
}

function closeSpaceModal() {
    main_modal.close();
    document.getElementById('space_modal').innerHTML = '';
}

// Switch space dialog: show spaces whose name contains every word typed, in any order
function filterSpaces(input) {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const li of document.querySelectorAll('#space_list li[data-name]')) {
        const match = words.every(w => li.dataset.name.includes(w));
        li.classList.toggle('hidden', !match);
        shown += match;
    }
    document.getElementById('space_list_empty').classList.toggle('hidden', shown > 0);
}

// Enter in the filter: go to the first matching space (not the current one)
function openFirstSpace() {
    const first = document.querySelector('#space_list li[data-name]:not(.hidden) a');
    if (first) window.location.href = first.href;
}

//
// Layout of the page: graph above, detail below, resizable
//
Split(['#split0', '#split1'], {
    direction: 'vertical',
    sizes: [70, 30],
    minSize: 100,
    snapOffset: 10,
    gutterAlign: 'end',
});

//
// Graph
//

// Theme colours for the parts of the graph drawn on the page background (edges).
// Cytoscape can't follow CSS or parse DaisyUI's oklch colours, so read the theme's
// variables and convert them to rgb through a canvas.
const colourCanvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
function themeRGB(variable) {
    colourCanvas.clearRect(0, 0, 1, 1);
    colourCanvas.fillStyle = '#000';
    colourCanvas.fillStyle = getComputedStyle(document.documentElement).getPropertyValue(variable).trim();
    colourCanvas.fillRect(0, 0, 1, 1);
    return [...colourCanvas.getImageData(0, 0, 1, 1).data.slice(0, 3)];
}
// WCAG contrast ratio between two rgb colours
function contrast(a, b) {
    const lum = c => c.map(v => { v /= 255; return v <= 0.03928 ? v/12.92 : ((v+0.055)/1.055) ** 2.4; })
                      .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
    const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
}
function themeColours() {
    const content = themeRGB('--color-base-content');
    const background = themeRGB('--color-base-300');   // behind the graph canvas
    const mix = (t) => content.map((v, i) => Math.round(v*t + background[i]*(1-t)));
    const css = c => `rgb(${c.join(',')})`;
    // Lines quieter than labels: the lightest blend that still has 3:1 contrast in this theme
    let t = 0.6;
    while (t < 1 && contrast(mix(t), background) < 3) t += 0.05;
    const line = mix(Math.min(t, 1));
    // Selection: the first theme accent colour that stands out from the background
    const selected = ['--color-primary', '--color-secondary', '--color-accent'].map(themeRGB)
        .find(c => contrast(c, background) >= 3) ?? content;
    // Labels sit in the edge: outlined in the edge colour, text in the background colour
    // (a cut-out look), or black/white if that doesn't stand out enough from the edge
    const labelOn = (edge) => contrast(background, edge) >= 4.5 ? background
        : (contrast([0, 0, 0], edge) >= contrast([255, 255, 255], edge) ? [0, 0, 0] : [255, 255, 255]);
    return {
        line: css(line),
        label: css(labelOn(line)),
        selected: css(selected),
        selectedLabel: css(labelOn(selected)),
    };
}

const graphStylesheet = (theme) => [
    {selector: 'edge',
     style: {'target-arrow-shape': 'triangle', 'curve-style': 'bezier', 'text-rotation': 'autorotate',
             'label': 'data(label)', 'text-wrap': 'wrap', 'width': 5, 'font-size': 4,
             'line-color': theme.line, 'target-arrow-color': theme.line,
             'color': theme.label, 'text-outline-color': theme.line, 'text-outline-width': 1}},
    {selector: 'node[kind != "box"]',
     style: {'content': 'data(label)', 'font-size': 4, 'width': '70px', 'text-wrap': 'wrap',
             'text-max-width': '60px', 'text-outline-width': 1, 'text-halign': 'center', 'text-valign': 'center'}},
    {selector: 'node[kind="Document"]',
     style: {'shape': 'round-rectangle', 'background-color': '#D6EED6', 'background-opacity': 'data(rat)',
             'text-outline-width': 0, 'text-outline-color': '#D6EED6'}},
    {selector: 'node[kind="Group"]',
     style: {'shape': 'round-hexagon', 'background-color': '#92B3A6', 'text-outline-color': '#92B3A6'}},
    {selector: 'node[kind="Person"]',
     style: {'shape': 'ellipse', 'background-color': '#90ABC3', 'text-outline-color': '#90ABC3'}},
    {selector: 'node[kind="Source"]',
     style: {'shape': 'round-octagon', 'background-color': '#A3A4C2', 'text-outline-color': '#A3A4C2'}},
    {selector: 'node[kind="File"]',
     style: {'shape': 'round-diamond', 'background-color': '#eee', 'text-outline-color': '#eee'}},
    {selector: 'node[kind="Missing"]',
     style: {'shape': 'round-diamond', 'background-color': '#ffcc99', 'text-outline-color': '#ffcc99'}},
    {selector: 'node:selected',
     style: {'background-color': '#f0eaaf', 'text-outline-color': '#f0eaaf'}},
    {selector: 'edge:selected',
     style: {'line-color': theme.selected, 'target-arrow-color': theme.selected,
             'color': theme.selectedLabel, 'text-outline-color': theme.selected}},
    // Boxes: a 'box' label node, and a 'boxparent' compound node holding the label and the boxed items
    {selector: 'node[kind="boxparent"]',
     style: {'shape': 'round-rectangle', 'background-color': 'data(bgcolor)', 'border-color': 'data(bgcolor)',
             'background-opacity': 0.4, 'border-opacity': 0.4, 'text-outline-color': 'data(bgcolor)'}},
    {selector: 'node[kind="box"]',
     style: {'content': 'data(label)', 'font-size': 8, 'shape': 'round-rectangle', 'padding': '10px',
             'z-index': -1, 'width': '60px', 'text-max-width': '50px', 'text-wrap': 'wrap',
             'text-outline-width': 0, 'text-halign': 'center', 'text-valign': 'center',
             'background-color': 'data(bgcolor)', 'background-opacity': 0.7}},
    {selector: '.cdnd-grabbed-node', style: {'background-color': 'red'}},
    {selector: '.cdnd-drop-target', style: {'border-color': 'red', 'border-style': 'dashed'}},
];

const cy = cytoscape({
    container: document.getElementById('cy'),
    elements: config.elements,
    style: graphStylesheet(themeColours()),
    minZoom: 0.1,
    maxZoom: 6,
    userZoomingEnabled: false,  // handled by the wheel listener below
    layout: {name: 'preset', fit: false, zoom: config.zoom, pan: config.pan},
});

// The theme menu changes data-theme on <html>: restyle the graph to match
new MutationObserver(() => cy.style(graphStylesheet(themeColours())))
    .observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});

// Wheel pans; ctrl-wheel (and trackpad pinch) zooms about the pointer
document.getElementById('cy').addEventListener('wheel', (e) => {
    e.preventDefault();
    if (e.ctrlKey) {
        const delta = Math.max(-1, Math.min(1, e.deltaY));
        const rect = e.currentTarget.getBoundingClientRect();
        cy.zoom({level: cy.zoom() * (1 - delta*0.05),
                 renderedPosition: {x: e.clientX - rect.left, y: e.clientY - rect.top}});
    } else {
        cy.panBy({x: -1.5*e.deltaX, y: -1.5*e.deltaY});
    }
}, {passive: false});

//
// Background image
//
if (config.background) {
    const layer = cy.cyCanvas({zIndex: -1});
    const canvas = layer.getCanvas();
    const ctx = canvas.getContext('2d');
    const background = new Image();
    const drawBackground = () => {
        layer.clear(ctx);
        layer.setTransform(ctx);
        const width = background.width * config.background.scale;
        const height = background.height * config.background.scale;
        ctx.globalAlpha = config.background.opacity;
        ctx.drawImage(background, -width/2, -height/2, width, height);
    };
    background.onload = () => {
        cy.on('render cyCanvas.resize', drawBackground);
        drawBackground();
    };
    background.src = config.background.url;
}

//
// Saving positions, pan and zoom
//
function nodePositions(nodes) {
    // boxparent compound nodes have no position of their own
    return nodes.filter('[kind != "boxparent"]').map(n => ({uid: n.id(), ...n.position()}));
}

function savePositions(nodes) {
    return postJSON(`${spaceUrl}/positions`, {nodes: nodePositions(nodes), pan: cy.pan(), zoom: cy.zoom()});
}

// Pan and zoom fire continuously: save once they settle
let viewportTimer = null;
cy.on('pan zoom', () => {
    clearTimeout(viewportTimer);
    viewportTimer = setTimeout(() => postJSON(`${spaceUrl}/positions`, {pan: cy.pan(), zoom: cy.zoom()}), 500);
});

// dragfreeon only reports the node under the pointer, so also save the selection dragged with it
cy.on('dragfreeon', (ev) => {
    const nodes = ev.target.data('kind') === 'boxparent'
          ? ev.target.children()
          : cy.nodes(':selected').union(ev.target);
    savePositions(nodes);
});

function runLayoutAndSave(options) {
    const layout = cy.elements().layout({name: 'fcose', ...options});
    layout.pon('layoutstop').then(() => savePositions(cy.nodes()));
    layout.run();
}

// Positions of all nodes that should stay put in a layout
function fixedNodes(nodes) {
    return nodes.filter('[kind != "boxparent"]').map(n => ({nodeId: n.id(), position: n.position()}));
}

//
// Selection: show details of the selected items
//
let selectTimer = null;
cy.on('select unselect', () => {
    // selecting many items fires an event for each: update the detail panel once
    clearTimeout(selectTimer);
    selectTimer = setTimeout(() => {
        const selected = cy.elements(':selected').map(e => e.id()).join(',');
        htmx.ajax('POST', `${spaceUrl}/detail`, {target: '#detail', values: {selected: selected}});
    }, 50);
});

//
// Boxes: drag items in and out
//
cy.compoundDragAndDrop({
    grabbedNode: node => node.data('kind') !== 'box',
    dropTarget: target => ['box', 'boxparent'].includes(target.data('kind')),
    dropSibling: () => false,
    newParentNode: (grabbedNode, dropSibling) => ({
        data: {label: '', kind: 'boxparent', bgcolor: dropSibling.data('bgcolor'), box: dropSibling.id()},
        selectable: false,
    }),
});

// Both a box label and its parent record the box uid in 'box'
cy.on('cdnddrop', (ev) => {
    const node = ev.target;
    const parent = node.data('parent');
    const box = parent ? cy.getElementById(parent).data('box') : null;
    if (box !== (node.data('box') ?? null)) {
        postJSON(`${spaceUrl}/boxitem`, {item: node.id(), box: box});
        node.data('box', box);
    }
});

//
// Actions
//
function hide(elements) {
    postJSON(`${spaceUrl}/hide`, {items: elements.map(e => e.id())});
    elements.remove();
}

// Add the neighbours of nodes to the space: scope 'all', 'group' or 'cite'
async function expand(scope, nodes) {
    const fixed = fixedNodes(cy.nodes());
    for (const node of nodes) {
        const response = await fetch(`${spaceUrl}/expand/${scope}/${node.id()}`, {method: 'POST'});
        if (!response.ok) {
            console.error(`expand ${node.id()} failed: ${response.status}`);
            continue;
        }
        const elements = await response.json();
        // skip anything already on the graph
        cy.add(elements.filter(e => cy.getElementById(e.data.id).empty()));
    }
    runLayoutAndSave({fixedNodeConstraint: fixed, fit: false});
}

// from https://stackoverflow.com/questions/9038625/detect-if-device-is-ios
function iOS() {
    return ['iPad Simulator', 'iPhone Simulator', 'iPod Simulator', 'iPad', 'iPhone', 'iPod'].includes(navigator.platform)
        || (navigator.userAgent.includes("Mac") && "ontouchend" in document);
}

function openTab(url) {
    // Safari on iOS won't accept '_blank'
    window.open(url, iOS() ? '_top' : '_blank');
}

//
// Context menus
//
const selectNearest = {content: 'Select Nearest', select: ele => { ele.neighborhood().select(); ele.select(); }};
const hideItem = {content: 'Hide', select: ele => hide(ele)};
const expandMenu = ['all', 'group', 'cite'].map(scope => ({
    content: '+' + scope[0].toUpperCase() + scope.slice(1),
    select: ele => expand(scope, [ele]),
}));

cy.cxtmenu({
    selector: 'node[kind="Document"],node[kind="File"]',
    commands: [
        selectNearest, hideItem, ...expandMenu,
        {content: 'View', select: ele => { cy.$().unselect(); ele.select(); openTab(`/view/${ele.id()}`); }},
        {content: 'File', select: ele => { cy.$().unselect(); ele.select(); openTab(`/file/${ele.id()}`); }},
    ],
});

cy.cxtmenu({
    selector: 'node[kind!="Document"][kind!="File"][kind!="box"][kind!="boxparent"]',
    commands: [selectNearest, hideItem, ...expandMenu],
});

cy.cxtmenu({
    selector: 'node[kind="box"]',
    commands: [
        {content: 'Edit', select: ele => openSpaceModal(`${spaceUrl}/box/${ele.id()}`)},
        {content: 'Delete', fillColor: 'rgba(200, 50, 50, 0.75)',
         select: ele => {
             if (confirm(`Delete box '${ele.data('label')}'? Its items stay in the space.`)) {
                 htmx.ajax('DELETE', `${spaceUrl}/box/${ele.id()}`, {swap: 'none'});
             }
         }},
    ],
});

cy.cxtmenu({
    selector: 'edge',
    commands: [selectNearest, hideItem],
});

// Background menu
cy.cxtmenu({
    selector: 'core',
    commands: [
        {content: 'Fit', select: () => cy.fit()},
        // Rerun the layout: on the selection if there is one, keeping the rest fixed
        {content: 'Lay', select: () => {
            const selected = cy.nodes(':selected');
            runLayoutAndSave(selected.length > 0 ? {fixedNodeConstraint: fixedNodes(cy.nodes(':unselected'))} : {});
        }},
        {content: 'Hide', select: () => hide(cy.elements(':selected'))},
        ...['all', 'group', 'cite'].map(scope => ({
            content: '+' + scope[0].toUpperCase() + scope.slice(1),
            select: () => expand(scope, cy.nodes(':selected')),
        })),
        {content: '+Box', select: () => openSpaceModal(`${spaceUrl}/box`)},
    ],
});

if (config.runLayout) {
    runLayoutAndSave({animate: false});
}
