# Party

A fun simulation of a party where attendees like and dislike each other, which affects how they
move around the room. A bar and a toilet add further pull. See `plan.md` for the design.

```
uv run party sample_config.toml
```

(Display and simulation are not implemented yet - currently only the config loader exists.)

## Config

See `sample_config.toml`. Likes range -5..5 (missing = 0, and likes are asymmetric); `bar` and
`toilet` range 1..5; `start` is a fraction of the room, (0,0) top-left to (1,1) bottom-right.
Maximum 50 people.
