/* Runtime frequency and bandwidth vote while GX is already powered. The
 * bandwidth index is limited to the table built by A650GmuBuildStartup. */
A650GmuStatus A650GmuSetFrequency(A650GmuDevice *d, unsigned perf_index, unsigned bandwidth_index,
                                  A650GmuGxResult *r)
{
    if (!r) return A650GmuArgument;
    *r = (A650GmuGxResult){0};
    if (!d || perf_index < 1 || perf_index > 7 || bandwidth_index > (A650GmuDdrVote ? 1u : 0u))
        return A650GmuArgument;
    if (d->poisoned || d->hfi.poisoned) return A650GmuPoisoned;
    if (!d->startup.completed) return A650GmuStateMismatch;
    A650GmuResult io = {0};
    if (core_read(d, GMU_SPTPRAC_PWR_CLK_STATUS, &r->gx_before, &io)) return A650GmuIoError;
    if (r->gx_before & GX_OFF_BITS) return A650GmuStateMismatch;
    const uint32_t vote[3] = {1, perf_index, bandwidth_index};
    uint32_t out[16];
    size_t count = 0;
    r->vote_status = AdrenoHfiExchange(&d->hfi, 30, vote, 3, 1000, hfi_wait, out, 16, &count, &r->vote_error);
    if (r->vote_status != AdrenoHfiSuccess)
        return r->vote_status == AdrenoHfiFirmwareError ? A650GmuProtocolError : A650GmuTimeout;
    if (core_read(d, GMU_SPTPRAC_PWR_CLK_STATUS, &r->gx_after, &io)) return A650GmuIoError;
    r->gx_on = !(r->gx_after & GX_OFF_BITS);
    return r->gx_on ? A650GmuSuccess : A650GmuStateMismatch;
}

