# Experiments by type

Read only the part that applies. If a design choice looks wrong, tell the mentor; do not repair it silently.

## Training and evaluating models
- Fix the data version, the code that makes the split, the list of members on each side, and what the preprocessing was fitted on.
- Record starting weights, steps, effective batch size, schedule, precision, stopping rule and how the checkpoint was chosen.
- Save predictions for each case and seed, so that any measure can be recomputed.
- Do quick tests first: can it learn a handful of examples; does each switch change something; does shuffling the labels destroy the result?
- Removing a part also changes size and cost. Record both.
- A fixed seed does not promise identical results on other hardware. Say how close a repeat should be.

## Language models and services
Record model identifier, date, full prompt, settings, tools, retrieved sources, errors, retries and cost. Keep raw answers where permitted, and never keys. A provider can change a model without notice, so promise a repeatable procedure, not the same words. Separate failures of the service from failures of the task.

## Simulation and numerical work
- Fix equations, units, boundary and starting conditions, grid, step, solver, tolerance and precision.
- Check against an exact or constructed solution, known limits and conserved quantities. Refine grid and step until the answer stops moving, and show it.
- Meeting the tolerance does not mean the error is small. Keep apart: error of the model, of the grid, of the solver, and of random sampling.
- Save the fields or paths, with units and coordinates, not only the final number. Keep runs that did not converge.

## Algorithms and optimization
- Fix the instances and how they were made, limits on time or evaluations, and the stopping rule.
- Compare with full enumeration on small cases. Include degenerate and infeasible ones.
- Report separately: proven best, feasible, no answer in time, out of memory. Do not compare only the instances everybody solved.

## Speed and load
- Say what the clock includes: loading, compiling, warm-up, transfer, waiting.
- Same output quality, precision, size and load on both sides, and check that the output is right.
- Wait for asynchronous work to finish before reading the clock. Keep cold and warm runs apart.
- Keep every reading, and report the slow tail as well as the middle. A hundred readings in one process are not a hundred experiments.

## Clusters
Save the job script, the resolved settings, job and task numbers, and the scheduler's own final state. A successful submission proves only submission. Time in the queue is not computing time.
