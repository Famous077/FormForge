import base64
import os

import streamlit as st
import streamlit.components.v1 as components


def load_css(file_path):
  if os.path.exists(file_path):
    with open(file_path) as f:
      st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def inject_local_font(font_path, font_name):
  if not os.path.exists(font_path):
    return

  with open(font_path, "rb") as f:
    encoded_font = base64.b64encode(f.read()).decode()

  # Register the font on the main Streamlit page (style.css references it by name)
  st.markdown(
      f"<style>@font-face {{font-family: '{font_name}'; "
      f"src: url('data:font/otf;base64,{encoded_font}') format('opentype'); "
      f"font-weight: 100 900; font-style: normal;}}</style>",
      unsafe_allow_html=True,
  )

  components.html(
      f"""
        <script>
        (function patchWebRTCStyles() {{
            function injectIntoIframe(iframe) {{
                try {{
                    const doc = iframe.contentDocument || iframe.contentWindow.document;
                    if (!doc || !doc.head) return;
                    if (doc.head.querySelector('#webrtc-custom-styles')) return;
                    const style = doc.createElement('style');
                    style.id = 'webrtc-custom-styles';
                    style.textContent = `
                        @font-face {{
                            font-family: 'AdobeClean';
                            src: url('data:font/otf;base64,{encoded_font}') format('opentype');
                            font-weight: 100 900;
                            font-style: normal;
                        }}
                        .MuiButtonBase-root,
                        .MuiButton-root,
                        .MuiButton-contained,
                        .MuiButton-text {{
                            border-radius: 0 !important;
                            font-family: 'AdobeClean', sans-serif !important;
                            letter-spacing: 0.05em !important;
                        }}
                    `;
                    doc.head.appendChild(style);
                }} catch (e) {{
                    console.warn('[patcher] could not inject:', e);
                }}
            }}

            function findAndPatch() {{
                const parentDoc = window.parent.document;
                const iframes = parentDoc.querySelectorAll('iframe');
                iframes.forEach(iframe => {{
                    if (iframe.src && iframe.src.includes('webrtc')) {{
                        if (iframe.contentDocument && iframe.contentDocument.readyState === 'complete') {{
                            injectIntoIframe(iframe);
                        }} else {{
                            iframe.addEventListener('load', () => injectIntoIframe(iframe));
                        }}
                    }}
                }});
            }}

            findAndPatch();
        }})();
        </script>
        """,
        height=0,
)

def inject_webrtc_styles():
  """Inject styles in the embedded WebRTC iframe after render."""
  components.html(
      """
        <script>
        (function patchWebRTCStyles() {
            function injectIntoIframe(iframe) {
                try {
                    const doc = iframe.contentDocument || iframe.contentWindow.document;
                    if (!doc || !doc.head) return;
                    if (doc.head.querySelector('#webrtc-custom-styles')) return;
                    const style = doc.createElement('style');
                    style.id = 'webrtc-custom-styles';
                    style.textContent = `
                        .streamlit-webrtc-container,
                        .streamlit-webrtc-container iframe {
                            border-radius: 0 !important;
                        }
                    `;
                    doc.head.appendChild(style);
                } catch (e) {
                    console.warn('[inject_webrtc_styles] could not inject:', e);
                }
            }

            function findAndPatch() {
                const parentDoc = window.parent.document;
                const iframes = parentDoc.querySelectorAll('iframe');
                iframes.forEach(iframe => {
                    if (iframe.src && iframe.src.includes('webrtc')) {
                        if (iframe.contentDocument && iframe.contentDocument.readyState === 'complete') {
                            injectIntoIframe(iframe);
                        } else {
                            iframe.addEventListener('load', () => injectIntoIframe(iframe));
                        }
                    }
                });
            }

            findAndPatch();
        })();
        </script>
        """,
        height=0,
  )
