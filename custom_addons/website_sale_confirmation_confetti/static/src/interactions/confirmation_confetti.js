import { browser } from '@web/core/browser/browser';
import { registry } from '@web/core/registry';
import { Interaction } from '@web/public/interaction';

import { launchConfetti, makePalette } from '@website_sale_confirmation_confetti/js/confetti';

/**
 * Confetti over the order confirmation page, once per order: not again when the page is
 * refreshed or shown again with the Back button.
 */
export class ConfirmationConfetti extends Interaction {
    static selector = '.o_wsale_confirmation_continue[data-confetti-order]';

    start() {
        // The visitor asked their device for less animation
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            return;
        }
        const key = `website_sale_confirmation_confetti:${this.el.dataset.confettiOrder}`;
        if (browser.sessionStorage.getItem(key)) {
            return;
        }
        browser.sessionStorage.setItem(key, '1');
        // The website's theme colors, as set in the editor
        const style = getComputedStyle(document.documentElement);
        const palette = makePalette(['--o-color-1', '--o-color-2'].map((name) => style.getPropertyValue(name).trim()));
        const confetti = launchConfetti({ palette });
        this.registerCleanup(confetti.stop);
    }
}

registry
    .category('public.interactions')
    .add('website_sale_confirmation_confetti.confirmation_confetti', ConfirmationConfetti);
