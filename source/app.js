// Keep the original Showcase tab interaction, now scoped to the two published slippage results.
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));

function select_tab(tab) {
  // Only the visible snapshot changes. All values are rendered at build time from Community.
  for (const item of tabs) {
    const selected = item === tab;
    item.setAttribute('aria-selected', String(selected));
    item.tabIndex = selected ? 0 : -1;
    document.getElementById(item.getAttribute('aria-controls')).hidden = !selected;
  }
}

// Follow native tab keyboard conventions and allow pointer selection.
for (const [index, tab] of tabs.entries()) {
  tab.addEventListener('click', () => select_tab(tab));
  tab.addEventListener('keydown', event => {
    const next_index = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    }[event.key];
    if (next_index === undefined) return;
    event.preventDefault();
    select_tab(tabs[next_index]);
    tabs[next_index].focus();
  });
}

// Collapse the mobile navigation after a selection, an outside click or Escape.
const nav = document.querySelector('nav');
const menu_button = document.querySelector('.menu_button');
function show_menu(open) {
  nav.classList.toggle('open', open);
  menu_button.setAttribute('aria-expanded', String(open));
  menu_button.querySelector('use').setAttribute('href', open ? '#close' : '#menu');
}
menu_button.addEventListener('click', () => show_menu(!nav.classList.contains('open')));
document.addEventListener('click', event => {
  if (!menu_button.contains(event.target) && nav.classList.contains('open')) show_menu(false);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && nav.classList.contains('open')) {
    show_menu(false);
    menu_button.focus();
  }
});

// Reflect the section in view. Language links preserve the visitor's position and selected cost case.
const links = Array.from(nav.querySelectorAll('a'));
const sections = links.map(link => document.querySelector(link.hash));
const language_links = Array.from(document.querySelectorAll('.language a'));
let current;
function update_navigation() {
  const at_end = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 3;
  const active = at_end ? sections.at(-1) : sections.filter(section =>
    section.getBoundingClientRect().top < Math.min(window.innerHeight * .38, 250)).at(-1) || sections[0];
  if (current === active) return;
  current = active;
  for (const link of links) {
    if (link.hash === '#' + current.id) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
  for (const link of language_links) link.hash = current.id;
}
window.addEventListener('scroll', update_navigation, {passive:true});
window.addEventListener('resize', update_navigation);
window.addEventListener('load', update_navigation);
update_navigation();

// Preserve the two-point comparison across language changes without cookies or local storage.
for (const link of language_links) {
  link.addEventListener('click', () => {
    const target = new URL(link.href);
    target.search = tabs[1].getAttribute('aria-selected') === 'true' ? '?slippage=2' : '';
    link.href = target.href;
  });
}
if (new URLSearchParams(location.search).get('slippage') === '2') select_tab(tabs[1]);

// A full-screen viewer opens the exact public asset. Direct image links still work without dialog support.
const viewer = document.querySelector('dialog');
const canvas = viewer.querySelector('.canvas');
const image = canvas.querySelector('img');
const zoom = viewer.querySelector('.zoom');
function set_zoom(expanded) {
  canvas.classList.toggle('expanded', expanded);
  zoom.textContent = expanded ? viewer.dataset.out : viewer.dataset.in;
  zoom.setAttribute('aria-pressed', String(expanded));
  canvas.scrollTo(0, 0);
}
for (const trigger of document.querySelectorAll('[data-viewer]')) {
  trigger.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || !viewer.showModal) return;
    event.preventDefault();
    image.alt = trigger.closest('figure').querySelector('img').alt;
    image.src = trigger.href;
    viewer.querySelector('strong').textContent = trigger.dataset.viewer;
    viewer.querySelector('.original').href = trigger.href;
    viewer.showModal();
    set_zoom(false);
  });
}

// Zoom around the clicked location. The keyboard control starts at the top left of the original.
zoom.addEventListener('click', () => set_zoom(!canvas.classList.contains('expanded')));
canvas.addEventListener('click', event => {
  const rect = image.getBoundingClientRect();
  const expanded = !canvas.classList.contains('expanded');
  set_zoom(expanded);
  if (expanded && event.target === image) {
    canvas.scrollLeft = (event.clientX - rect.left) / rect.width * image.naturalWidth - canvas.clientWidth / 2;
    canvas.scrollTop = (event.clientY - rect.top) / rect.height * image.naturalHeight - canvas.clientHeight / 2;
  }
});
viewer.querySelector('.close').addEventListener('click', () => viewer.close());
viewer.addEventListener('click', event => {
  if (event.target === viewer) viewer.close();
});
