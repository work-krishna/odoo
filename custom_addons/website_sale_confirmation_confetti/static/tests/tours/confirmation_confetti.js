import { registry } from '@web/core/registry';

const confetti = 'canvas.o_wsale_confetti';

registry.category('web_tour.tours').add('website_sale_confirmation_confetti', {
    steps: () => [
        {
            content: 'Confetti over the page',
            trigger: confetti,
            run() {
                const rect = document.querySelector(confetti).getBoundingClientRect();
                // The scrollbar aside
                const coversWindow = rect.left === 0 && rect.top === 0
                    && rect.width >= window.innerWidth - 20 && rect.height >= window.innerHeight - 20;
                if (!coversWindow) {
                    throw new Error(`The confetti should cover the window, got ${JSON.stringify(rect)}`);
                }
            },
        },
        {
            content: 'The "Shop more" button can be clicked through the confetti',
            trigger: '.o_wsale_confirmation_continue a[href="/shop"]',
            run() {
                const rect = this.anchor.getBoundingClientRect();
                const el = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
                if (!this.anchor.contains(el)) {
                    throw new Error(`Expected the button under the confetti, got ${el?.outerHTML}`);
                }
            },
        },
        {
            content: 'The confetti is gone after a few seconds',
            trigger: `body:not(:has(${confetti}))`,
            timeout: 15000,
        },
        {
            content: 'Refresh the page',
            trigger: '.o_wsale_confirmation_continue',
            run: () => window.location.reload(),
            expectUnloadPage: true,
        },
        {
            content: 'No confetti a second time for the same order',
            trigger: '.o_wsale_confirmation_continue',
            async run() {
                await new Promise((resolve) => setTimeout(resolve, 1500));
                if (document.querySelector(confetti)) {
                    throw new Error('The confetti should only show once per order');
                }
            },
        },
    ],
});
