from django import forms
from django.utils.html import escape, format_html
from django.utils.translation import gettext as _


class MarkdownEditorWidget(forms.Textarea):
    """
    Textarea turned into the Markdown editor (EasyMDE + custom toolbar) by the admin bundle
    (frontend/admin/markdown-editor.js, loaded by templates/admin/base_site.html).
    """

    def __init__(self, attrs=None):
        super().__init__({"data-markdown-editor": "", **(attrs or {})})


class IconPreviewWidget(forms.TextInput):
    """
    TextInput with live preview of RPG Awesome / Font Awesome icons.
    The user types the classes as the public site uses them (e.g., `ra ra-sword` or
    `fa-solid fa-dragon`), and we display <i class="{val}"> right next to it.
    The icon fonts come from the admin bundle (templates/admin/base_site.html).
    """

    input_type = "text"

    def render(self, name, value, attrs=None, renderer=None):
        input_html = super().render(name, value, attrs=attrs, renderer=renderer)

        input_id = (attrs or {}).get("id", f"id_{name}")
        preview_id = f"{input_id}_preview"
        hint_id = f"{input_id}_hint"

        extra = format_html(
            """
            <div class="wf-icon-preview">
              <i id="{preview_id}" class="wf-icon-preview__icon {ra_class}" aria-hidden="true"></i>
              <span id="{hint_id}" class="wf-icon-preview__hint" data-unknown="{unknown}"></span>
            </div>
            <script>
            (function() {{
              var inp = document.getElementById("{input_id}");
              var prev = document.getElementById("{preview_id}");
              var hint = document.getElementById("{hint_id}");

              function isValidIcon(el) {{
                  try {{
                      var c = globalThis.getComputedStyle(el, '::before').getPropertyValue('content');
                      return c && c !== 'none' && c !== 'normal' && c !== '""';
                  }} catch(e) {{
                      return false;
                  }}
              }}

              function update() {{
                var val = (inp.value || '').trim();
                prev.className = 'wf-icon-preview__icon';
                if (!val) {{
                  hint.textContent = '';
                  return;
                }}
                // Same rule as the public site: the typed classes, as is
                prev.className = 'wf-icon-preview__icon ' + val;

                // small delay to allow the style to apply
                requestAnimationFrame(function() {{
                  if (isValidIcon(prev)) {{
                    hint.textContent = '';
                    hint.classList.remove('wf-icon-preview__hint--error');
                  }} else {{
                    hint.textContent = hint.dataset.unknown;
                    hint.classList.add('wf-icon-preview__hint--error');
                  }}
                }});
              }}

              inp.addEventListener('input', update);
              update();
            }})();
            </script>
            """,
            preview_id=preview_id,
            input_id=input_id,
            hint_id=hint_id,
            unknown=_("(no preview: unknown icon class?)"),
            ra_class=escape(value) if value else "",
        )

        return format_html("{}{}", input_html, extra)
