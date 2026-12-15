    // Local resource experiment only. No AIR, production VM or consensus claim.
    fn simulate_chain(&mut self, addr: &OperandsAddresses) -> Result<(), VirtualMachineError> {
        let bad = || VirtualMachineError::InvalidInstructionEncoding;
        let desc = self.segments.memory.get_relocatable(addr.dst_addr)?;
        let base = self.segments.memory.get_relocatable(addr.op0_addr)?;
        let limit = self.segments.memory.get_relocatable(addr.op1_addr)?;
        let out = self.segments.memory.get_relocatable(self.run_context.get_ap())?;
        let input: [u32; 12] = self.get_u32_range(desc, 12)?.try_into().map_err(|_| bad())?;
        let [header, hi, lo_addr, hi_addr, start, end, pairs, a,b,c,d,top] = input;
        let layer = (header >> 12) & 15;
        let kind = (header >> 8) & 15;
        let depth = (header >> 28) + 16 * (hi & 1);
        let ordinary = 18 + layer % 2;
        if hi > 1 || top > 1 || start > end || header & 255 != 0 {return Err(bad());}
        match kind {
            0 if layer < 4 && depth < ordinary + 3 && end <= (if layer%2 == 0 {53} else {42})
                && pairs == (if depth < ordinary {0} else {(ordinary + 1)/2}) => {},
            3 if layer <= 14 && depth <= 3 && end <= 19 && pairs == 0 => {},
            _ => return Err(bad()),
        }
        let n = (10*pairs) as usize;
        if (base + n)? != limit {return Err(bad());}
        let table = self.get_u32_range(base,n)?;
        if table.chunks_exact(5).any(|x|x[4]>1) {return Err(bad());}
        for i in 0..12usize {self.segments.memory.mark_as_accessed((desc+i)?);}
        for i in 0..n {self.segments.memory.mark_as_accessed((base+i)?);}
        let mut state = [a,b,c,d,top];
        let iv = [0x6b08e647,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
        for s in start..end {
            let row = if pairs == 0 { &[0u32;10][..] } else {
                let i = 10*(((depth-ordinary)*3+end-1-s)%pairs) as usize;
                &table[i..i+10]
            };
            let flags = state[4]+2*row[4]+4*row[9];
            let msg = [header,hi+2*s+256*flags,lo_addr,hi_addr,state[0],state[1],state[2],state[3],
                row[0],row[1],row[2],row[3],row[5],row[6],row[7],row[8]];
            let h = blake2s_compress(&iv,&msg,64,0,u32::MAX,0);
            let m = if (kind,layer,depth,s)==(3,14,2,0) {143} else {135};
            let r = ((h[4] as u64 + ((h[5] as u64)<<32)) % m) as u32;
            state = [h[0],h[1],h[2],(h[3]&0x1ffffff) | ((r&127)<<25),r>>7];
        }
        for (i,v) in state.iter().enumerate() {
            self.segments.memory.insert_as_accessed((out + i)?, MaybeRelocatable::Int(Felt252::from(*v)))?;
        }
        *self.extended_resource_counter.entry(ExtendedExecutionResourceType::BlakeFinalize).or_insert(0)
            += (end-start) as usize;
        Ok(())
    }
