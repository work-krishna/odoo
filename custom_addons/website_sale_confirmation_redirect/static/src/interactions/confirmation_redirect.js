import { registry } from '@web/core/registry';
import { Interaction } from '@web/public/interaction';

/**
 * Counts down the seconds shown on the order confirmation page, then takes the customer to the
 * home page, unless they chose to stay.
 */
export class ConfirmationRedirect extends Interaction {
    static selector = '.o_wsale_confirmation_continue[data-redirect-delay]';
    dynamicContent = {
        _window: {
            // Back to this page from the browser's memory (Back button): it isn't loaded again
            't-on-pageshow': (ev) => ev.persisted && this.stay(),
        },
        '.o_wsale_confirmation_redirect': {
            't-att-class': () => ({ 'd-none': this.stopped }),
        },
        '.o_wsale_confirmation_countdown': {
            't-out': () => this.remaining,
        },
        '.o_wsale_confirmation_stay': {
            't-on-click.prevent': this.stay,
        },
    };

    setup() {
        this.remaining = parseInt(this.el.dataset.redirectDelay) || 0;
        // A customer who comes back to this page with the Back button wants to see it
        const [navigation] = performance.getEntriesByType('navigation');
        this.stopped = !this.remaining || navigation?.type === 'back_forward';
    }

    start() {
        if (this.stopped) {
            return;
        }
        const intervalId = setInterval(() => {
            this.tick();
            this.updateContent();
        }, 1000);
        this.registerCleanup(() => clearInterval(intervalId));
    }

    tick() {
        // The countdown waits while the customer is on another tab, e.g. the printed order
        if (this.stopped || document.hidden) {
            return;
        }
        this.remaining--;
        if (this.remaining <= 0) {
            this.stopped = true;
            window.location.assign(this.el.dataset.redirectUrl || '/');
        }
    }

    stay() {
        this.stopped = true;
    }
}

registry
    .category('public.interactions')
    .add('website_sale_confirmation_redirect.confirmation_redirect', ConfirmationRedirect);
