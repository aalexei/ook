// Shared by every page (loaded from base.html)

// Dialogs: content from url is loaded into #modal_content inside main_modal.
// Shown once htmx has settled the content: the htmx.ajax promise resolves before a
// new form is wired up, and a quick click would then submit it as a plain form.
function openModal(url) {
    const target = document.getElementById('modal_content');
    target.addEventListener('htmx:afterSettle', () => main_modal.showModal(), {once: true});
    return htmx.ajax('GET', url, target);
}

function closeModal() {
    main_modal.close();
    document.getElementById('modal_content').innerHTML = '';
}
