// The API sends UTC timestamps without a timezone suffix, which `new Date()`
// would read as local time and shift by the user's UTC offset.
export const parseUtc = (iso) => new Date(/(Z|[+-]\d\d:?\d\d)$/.test(iso) ? iso : `${iso}Z`)
