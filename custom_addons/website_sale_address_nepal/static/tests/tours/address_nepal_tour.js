import { registry } from '@web/core/registry';

function checkSelected(selector, label) {
    return () => {
        const text = document.querySelector(selector).selectedOptions[0]?.textContent.trim();
        if (text !== label) {
            throw new Error(`${selector} shows "${text}", expected "${label}"`);
        }
    };
}

registry.category('web_tour.tours').add('website_sale_address_nepal', {
    url: '/my/address?address_type=delivery',
    steps: () => [
        { content: "Nepal, not editable", trigger: 'select[name="country_id"]:disabled:contains(Nepal)' },
        { content: "One optional field", trigger: 'label[for="o_street"].label-optional:contains(Landmark)' },
        { content: "Extra delivery address: email optional", trigger: 'label[for="o_email"].label-optional' },
        { trigger: 'input[name="name"]', run: 'edit Gift Receiver' },
        { trigger: 'input[name="phone"]', run: 'edit 9841234567' },
        { trigger: 'input[name="street"]', run: 'edit Lakeside Road, House no. 6, opposite the boat station' },

        { content: "Choose Gandaki", trigger: 'select[name="state_id"]', run: 'selectByLabel Gandaki' },
        {
            content: "Only Gandaki's districts are listed",
            trigger: 'select[name="ncm_district"]:has(option:contains(Kaski)):not(:has(option:contains(Kathmandu)))',
        },
        { content: "Back to all provinces", trigger: 'select[name="state_id"]', run: 'selectByLabel Province...' },
        { trigger: 'select[name="ncm_district"]:has(option:contains(Kathmandu))' },
        { content: "District first", trigger: 'select[name="ncm_district"]', run: 'selectByLabel Kathmandu' },
        {
            content: "Its province is filled in",
            trigger: 'select[name="ncm_area_id"]:has(option:contains(Tinkune))',
            run: checkSelected('select[name="state_id"]', 'Bagmati'),
        },
        { content: "Another province", trigger: 'select[name="state_id"]', run: 'selectByLabel Gandaki' },
        {
            content: "Kathmandu and its areas are cleared",
            trigger: 'select[name="ncm_area_id"]:not(:has(option:contains(Tinkune)))',
            run: checkSelected('select[name="ncm_district"]', 'District...'),
        },
        { trigger: 'select[name="ncm_district"]', run: 'selectByLabel Kaski' },
        { trigger: 'select[name="ncm_area_id"]:has(option:contains(Lakeside))' },
        { trigger: 'select[name="ncm_area_id"]', run: 'selectByLabel Lakeside' },
        { content: "Save", trigger: '#save_address', run: 'click', expectUnloadPage: true },
        {
            content: "Back on the address list",
            trigger: 'body:not(:has(#save_address)):contains(Gift Receiver)',
        },
    ],
});
