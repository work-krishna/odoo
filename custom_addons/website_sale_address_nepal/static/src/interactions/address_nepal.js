import { patch } from '@web/core/utils/patch';
import { CustomerAddress } from '@portal/interactions/address';

/**
 * Province → District → Delivery area: the district list follows the chosen province, and
 * choosing a district first fills in its province. The district is mandatory.
 */
patch(CustomerAddress.prototype, {
    setup() {
        super.setup();
        if (!this.ncmDistrictSelect || !this.addressForm.state_id) {
            return;
        }
        this.ncmAllDistricts = [...this.ncmDistrictSelect.options]
            .filter((option) => option.value)
            .map((option) => ({
                value: option.value,
                label: option.textContent,
                province: option.dataset.province || '',
            }));
        // An address saved before the province was asked: take it from its district.
        const province = this.ncmDistrictSelect.selectedOptions[0]?.dataset.province;
        if (province && !this.addressForm.state_id.value) {
            this.addressForm.state_id.value = province;
        }
        this._filterNcmDistricts();
    },

    async _onChangeCountry() {
        const result = await super._onChangeCountry(...arguments);
        if (this.ncmDistrictSelect) {
            // The base script drops "required" from fields the server didn't list; the
            // district isn't a contact field, so it is never listed.
            this._markRequired('ncm_district', true);
        }
        return result;
    },

    async onChangeState() {
        await super.onChangeState(...arguments);
        if (this.ncmAllDistricts) {
            this._filterNcmDistricts();
        }
    },

    async onChangeNcmDistrict() {
        const province = this.ncmDistrictSelect.selectedOptions[0]?.dataset.province;
        if (this.ncmAllDistricts && province && this.addressForm.state_id.value !== province) {
            this.addressForm.state_id.value = province;
            this._filterNcmDistricts();
        }
        return super.onChangeNcmDistrict(...arguments);
    },

    /**
     * Rebuild the district list for the chosen province (all districts when none is chosen).
     * Options are rebuilt rather than hidden: Safari on iPhone ignores hidden options.
     */
    _filterNcmDistricts() {
        const province = this.addressForm.state_id.value;
        const current = this.ncmDistrictSelect.value;
        const districts = this.ncmAllDistricts.filter(
            (district) => !province || !district.province || district.province === province
        );
        const keepCurrent = districts.some((district) => district.value === current);
        this.ncmDistrictSelect.options.length = 1; // Keep the "District..." placeholder.
        for (const district of districts) {
            const option = new Option(district.label, district.value);
            if (district.province) {
                option.dataset.province = district.province;
            }
            this.ncmDistrictSelect.appendChild(option);
        }
        this.ncmDistrictSelect.value = keepCurrent ? current : '';
        if (current && !keepCurrent) {
            this.ncmAreaSelect.options.length = 1; // Its areas belonged to the old district.
        }
    },
});
