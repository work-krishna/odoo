{
    'name': 'Live Chat: Movable Button, Short-Lived Notification',
    'version': '19.0.1.0.0',
    'summary': 'Visitors can drag the floating chat button with a finger and it stays where they put '
               'it; its "Need help? Chat with us." text can be closed and hides by itself',
    'description': """
The floating live chat button of the website could only be dragged on a phone
after holding it still for a moment (a quick swipe scrolled the page instead),
and it went back to its corner on every page. Its notification text ("Need
help? Chat with us.") stayed next to it all the time, over the page.

Moving the button
-----------------
- On touch screens, sliding a finger on the button moves it right away. A
  tap still opens the chat.
- With a mouse, dragging works as before.
- The place is remembered by the browser (as a share of the screen, so it
  stays on screen after rotating the phone or resizing the window) and used
  on every page. While a chat window is open the button goes back to its
  corner, as before, and returns to its place when the window is closed.
- Odoo's "..." menu ("Reset initial position") is not shown after a move:
  visitors move the button back by dragging it.

The notification text
---------------------
- It has a close (x) button.
- It hides by itself after 8 seconds, and when the button is moved.
- Once hidden, it isn't shown again until the visitor's next browsing session
  (sessionStorage).
- When the button is on the left half of the screen, the text opens on its
  right.

The text itself is the channel's "Notification text" (Live Chat >
Configuration > Channels > Widget); it shows when the channel rule's action is
"Show with notification".
""",
    'category': 'Website/Live Chat',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['im_livechat'],
    'assets': {
        # The website's chat runs in a shadow root styled by this bundle
        # (im_livechat.assets_embed_external includes it), and web.assets_frontend
        # includes it for the scripts.
        'im_livechat.assets_embed_core': [
            'im_livechat_button_movable/static/src/embed/**/*',
        ],
        'web.assets_tests': [
            'im_livechat_button_movable/static/tests/tours/**/*',
        ],
    },
    'installable': True,
}
