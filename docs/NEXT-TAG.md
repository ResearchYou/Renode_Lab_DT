# For the image after lk20

1. `loop_late` and `reset_loop_late` start at two thirds of the plan and were stopped at 79 to 88 % of it. They start at half the plan, or
   sooner, so that the budget ends them before 85 % on any node.
2. labkit 1.15.0: it judges a loop of resets that begins inside a slice, and its sentence about the budget replaces the present one.
