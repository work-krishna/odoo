{
    'name': 'Live Chat: Chatbot Uses the Customer Account',
    'version': '19.0.1.0.0',
    'summary': "The chatbot doesn't ask a signed-in customer for the email or phone number already on their account",
    'description': """
A chatbot's "Email" and "Phone" questions are asked to every visitor, even a
customer who is signed in and whose account already holds that information.

With this module the chatbot skips those questions for a signed-in visitor:

- "Email" is skipped when the account has a valid email address.
- "Phone" is skipped when the account has a phone number.

Visitors who aren't signed in, and accounts missing that detail, are asked as
before. A lead created by the chatbot is linked to the customer's contact, so
it gets the email and phone from the account.

A question that opens the conversation (the script's first question) is still
asked, because the chat needs a first answer to start.
""",
    'category': 'Website/Live Chat',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['im_livechat'],
    'installable': True,
}
