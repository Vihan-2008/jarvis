'use strict';
const asked = new URLSearchParams(location.search), problem = asked.get('problem'), $ = id => document.getElementById(id);
document.documentElement.classList.toggle('light', !!asked.get('light'));
if (problem) { $('what').textContent = 'JARVIS did not start'; $('why').textContent = problem; $('line').hidden = true; $('why').hidden = $('again').hidden = false; $('again').focus(); }
$('again').onclick = () => window.jarvisShell?.retry();
