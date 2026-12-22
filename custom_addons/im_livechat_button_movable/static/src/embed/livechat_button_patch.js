import { LivechatButton } from "@im_livechat/embed/common/livechat_button";
import { MOVED_EVENT } from "@im_livechat_button_movable/embed/chat_hub_patch";
import { useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

/** sessionStorage key set once the notification text has been hidden. */
export const TEXT_HIDDEN_KEY = "im_livechat_button_movable.text_hidden";
/** How long (ms) the notification text stays before hiding by itself. */
export const TEXT_DURATION = 8000;

patch(LivechatButton.prototype, {
    setup() {
        super.setup(...arguments);
        this.textState = useState({
            hidden: browser.sessionStorage.getItem(TEXT_HIDDEN_KEY) === "1",
        });
        useBus(this.env.bus, MOVED_EVENT, () => this.hideText());
        useEffect(
            (textShown) => {
                if (!textShown) {
                    return;
                }
                const timeout = browser.setTimeout(() => this.hideText(), TEXT_DURATION);
                return () => browser.clearTimeout(timeout);
            },
            () => [this.isTextShown]
        );
    },

    /** The notification text: core's condition, unless hidden this session. */
    get isTextShown() {
        return Boolean(
            this.isShown &&
                this.store.livechat_rule?.action === "display_button_and_text" &&
                !this.textState.hidden
        );
    },

    hideText() {
        if (!this.textState.hidden) {
            this.textState.hidden = true;
            browser.sessionStorage.setItem(TEXT_HIDDEN_KEY, "1");
        }
    },
});
